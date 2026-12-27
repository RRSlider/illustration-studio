"""Optional CPU tagger. Setup downloads only model files and Python dependencies."""

from pathlib import Path
import sys, os, json, subprocess

root = Path.home() / ".cache" / "illustration-studio-dev" / "wd-vit-v3"
env = root / "env"
python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
files = {
    "selected_tags.csv": "298633d94d0031d2081c0893f29c82eab7f0df00b08483ba8f29d1e979441217",
    "model.onnx": "35f23693620b668f4d53fd3c62bf65e40af739bc52c7eb0fbc49258b58d065b6",
}


def setup():
    import venv, urllib.request, hashlib, shutil

    root.mkdir(exist_ok=True, parents=True)
    if not python.exists():
        venv.create(env, with_pip=True)
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--only-binary=:all:",
            "Pillow>=10",
            "numpy>=1.26,<3",
            "onnxruntime>=1.18,<2",
        ],
        check=True,
    )

    def digest(p):
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1048576), b""):
                h.update(chunk)
        return h.hexdigest()

    for name, want in files.items():
        dest = root / name
        if dest.exists() and digest(dest) == want:
            continue
        print("Downloading", name, flush=True)
        tmp = dest.with_suffix(".partial")
        with (
            urllib.request.urlopen(
                "https://huggingface.co/SmilingWolf/wd-vit-tagger-v3/resolve/7f6b584d0bd3f55c4531f14ba3d4761b2bccdc0f/"
                + name,
                timeout=120,
            ) as r,
            tmp.open("wb") as f,
        ):
            shutil.copyfileobj(r, f)
        if digest(tmp) != want:
            raise ValueError("File verification failed. Retry setup.")
        tmp.replace(dest)
    print("Ready. Return to the Reference desk.")


import threading, atexit
from functools import lru_cache


@lru_cache(maxsize=1)
def model():
    import csv, onnxruntime as ort

    opt = ort.SessionOptions()
    opt.intra_op_num_threads = (
        int(sys.argv[2]) if len(sys.argv) == 3 and sys.argv[1] == "serve" else 2
    )
    opt.inter_op_num_threads = 1
    opt.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    opt.add_session_config_entry("session.intra_op.allow_spinning", "0")
    s = ort.InferenceSession(
        str(root / "model.onnx"), opt, providers=["CPUExecutionProvider"]
    )
    with (root / "selected_tags.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    return s, rows


def character_scores(rows, scores):
    candidates = [
        (r["name"], round(float(v), 4))
        for r, v in zip(rows, scores)
        if r["category"] == "4" and v >= 0.05
    ]
    return dict(sorted(candidates, key=lambda pair: -pair[1])[:3])


@lru_cache(maxsize=1)
def face_detector():
    # The tagger subprocess uses -I. Load only the sibling desktop detector.
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location("vision", Path(__file__).with_name("vision.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.Detector()
    except (ImportError, OSError, ValueError):
        return None


def profile_features(data, raw):
    import numpy as np
    from PIL import Image, ImageOps

    def palette(image):
        hsv = np.asarray(image.resize((48, 48)).convert("HSV"))
        counts = np.histogramdd(hsv.reshape(-1, 3), bins=(12, 3, 3), range=((0, 256),)*3)[0]
        return {str(i): int(v) for i, v in enumerate(counts.flat) if v}

    im = Image.fromarray(data[0]).convert("RGB")
    # Ignore white padding when estimating the global palette.
    profile = {"tags": raw, "color": palette(im.crop((64, 64, 384, 384)))}
    detector = face_detector()
    if detector:
        faces = detector.boxes(im, "face")
        if len(faces) == 1:
            face = im.crop(faces[0])
            if min(face.size) >= 24:
                profile["face"] = palette(face)
                eyes = detector.boxes(face, "eye")
                if eyes:
                    profile["eyes"] = palette(face.crop(max(eyes, key=lambda b: (b[2]-b[0])*(b[3]-b[1]))))
                crop = ImageOps.pad(face.convert("RGBA"), (448, 448), color="white")
                profile["detail"] = predict(crop.tobytes(), False, visual=False)["raw"]
    return profile


# Only these concepts use the second view. Subject and identity scores stay
# on the original square-padded input. This file also runs as an isolated worker.
LIGHT = ("candlelight backlighting sunlight moonlight sunset dappled_sunlight "
         "sidelighting spotlight light_rays neon_lights colored_shadow twilight "
         "shadow dusk night bokeh lens_flare").split()
RENDER = ("anime_coloring lineart painterly high_contrast watercolor_(medium) "
          "screentones no_lineart traditional_media crosshatching outline "
          "halftone sketch sepia monochrome greyscale").split()
VISUAL_META = set(RENDER) | set(("mixed_media faux_traditional_media "
    "acrylic_paint_(medium) ballpoint_pen_(medium) calligraphy_brush_(medium) "
    "colored_pencil_(medium) graphite_(medium) ink_(medium) marker_(medium) "
    "millipen_(medium) nib_pen_(medium) painting_(medium) pastel_(medium) "
    "watercolor_pencil_(medium)").split())
VISUAL = VISUAL_META | set(LIGHT)


def scene_detail(rgb, session):
    import numpy as np
    from PIL import Image

    # Strip the uniform white letterbox on both browser and file inputs.
    ys, xs = np.where(rgb.min(axis=2) < 249)
    if not xs.size:
        return None
    area = rgb[ys.min():ys.max()+1, xs.min():xs.max()+1]
    h, w = area.shape[:2]
    if min(h, w) < 48:
        return None
    size = int(min(h, w) * .88)
    x, y = (w-size)//2, (h-size)//2
    crop = Image.fromarray(area[y:y+size, x:x+size]).resize((448, 448), Image.Resampling.LANCZOS)
    tensor = np.asarray(crop, dtype=np.float32)[None, :, :, ::-1].copy()
    detail = session.run(None, {session.get_inputs()[0].name: tensor})[0][0]
    return detail, scene_features(area)


def scene_features(area):
    import numpy as np
    from PIL import Image

    pixels = np.asarray(Image.fromarray(area).resize((160, 160)), dtype=np.float32)/255
    lum = .299*pixels[:,:,0] + .587*pixels[:,:,1] + .114*pixels[:,:,2]
    chroma = np.ptp(pixels, axis=2)
    rim = np.concatenate((lum[:24].ravel(), lum[:, :24].ravel(), lum[:, -24:].ravel()))
    gradient = np.hypot(*np.gradient(lum))
    return dict(contrast=float(lum.std()), color=float(chroma.mean()),
        dark=float((lum < .22).mean()), edges=float((gradient > .13).mean()),
        rim=float(rim.mean()-lum[40:120,40:120].mean()),
        warmth=float((pixels[:,:,0] - pixels[:,:,2]).mean()))


def visual_scores(rows, base, detail, features):
    # The crop can support a weak hypothesis but cannot overrule the full frame.
    cues = {
        "candlelight": ("candle", "flame"), "moonlight": ("moon", "full_moon"),
        "sunlight": ("sun", "light_rays"), "neon_lights": ("city_lights",),
        "watercolor_(medium)": ("traditional_media",), "screentones": ("halftone",),
    }
    result = {}
    names = {r["name"]: i for i, r in enumerate(rows) if r["category"] == "0"}
    for tag in VISUAL.intersection(names):
        i = names[tag]
        p, q = float(base[i]), float(detail[i])
        score = p + .45 * min(.5, max(0, q-p))
        if score < .01:
            continue
        support = max((float(base[names[t]]) for t in cues.get(tag, ()) if t in names), default=0)
        if tag == "backlighting" and features["rim"] > .12:
            support = max(support, .6)
        if tag == "high_contrast" and features["contrast"] > .29:
            support = max(support, .7)
        if tag in ("monochrome", "greyscale") and features["color"] < .025:
            support = max(support, .7)
        if tag == "lineart" and features["edges"] > .07 and features["color"] < .06:
            support = max(support, .5)
        if tag == "candlelight" and features["dark"] > .25 and features["warmth"] > .07:
            support = min(1, support * 1.5)
        score = round(min(1., score + min(.22, .85 * score) * support), 4)
        if score >= .05:
            result[tag] = score
    return result


def predict(b, file, profile=False, *, visual=True):
    import numpy as np

    if file:
        from PIL import Image, ImageOps
        import io, base64

        im = Image.open(io.BytesIO(b), formats=["JPEG", "PNG", "WEBP"])
        if im.width * im.height > 40000000 or getattr(im, "is_animated", False):
            raise ValueError("Unsupported image")
        im = ImageOps.exif_transpose(im).convert("RGBA")
        bg = Image.new("RGBA", im.size, "white")
        bg.alpha_composite(im)
        im = ImageOps.pad(bg, (448, 448), color="white")
        preview = io.BytesIO()
        im.convert("RGB").save(preview, "JPEG", quality=85)
        b = im.tobytes()
    data = np.frombuffer(b, dtype=np.uint8).reshape(1, 448, 448, 4)
    x = data[:, :, :, [2, 1, 0]].astype(np.float32)
    s, rows = model()
    y = s.run(None, {s.get_inputs()[0].name: x})[0][0]
    if len(y) != len(rows):
        raise ValueError("Tag vocabulary mismatch")
    raw = {
        r["name"]: round(float(v), 4)
        for r, v in zip(rows, y)
        if r["category"] == "0" and v >= 0.05
    }
    result = (
        dict(raw=raw, characters=character_scores(rows, y), preview=base64.b64encode(preview.getvalue()).decode())
        if file
        else dict(raw=raw, characters=character_scores(rows, y))
    )
    if profile:
        result["profile"] = profile_features(data, raw)
    if visual:
        scene = scene_detail(data[0, :, :, :3], s)
        if scene:
            result["singleView"] = {t: p for t, p in raw.items() if t in VISUAL}
            result["visualFeatures"] = {k: round(v, 4) for k, v in scene[1].items()}
            result["raw"] = {**raw, **visual_scores(rows, y, *scene)}
    return result


def serve():
    # Length-prefixed binary input, one JSON line per response.
    stream = sys.stdin.buffer
    while True:
        header = stream.read(5)
        if len(header) != 5:
            return
        size = int.from_bytes(header[1:], "big")
        if not 0 < size <= 25000000:
            return
        data = stream.read(size)
        if len(data) != size:
            return
        try:
            reply = {"result": predict(data, bool(header[0] & 1), bool(header[0] & 2))}
        except Exception:
            reply = {
                "error": "Unable to analyze this image. Check the file, memory and Tagger setup."
            }
        del data
        print(json.dumps(reply), flush=True)
        del reply


_lock = threading.RLock()
_worker = None
_idle = None


def release(timer=None):
    global _worker, _idle
    with _lock:
        if timer is not None and timer is not _idle:
            return
        if _idle:
            _idle.cancel()
        _idle = None
        if _worker is None:
            return
        p, _worker = _worker, None
        try:
            p.stdin.close()
            p.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            p.kill()
            p.wait()
        finally:
            p.stdout.close()


atexit.register(release)


def analyze(data, file=False, *, characters=False, profile=False):
    import base64

    return analyze_bytes(
        base64.b64decode(data, validate=True), file, characters=characters, profile=profile
    )


def analyze_bytes(b, file=False, *, characters=False, profile=False):
    global _worker, _idle
    executable = python
    if not executable.exists() and (
        Path(sys.prefix).parent.name in ("desktop", "IllustrationStudioDev")
    ):
        executable = Path(sys.executable)
    if not executable.exists() or not all((root / n).exists() for n in files):
        raise ValueError("Run Setup Tagger once from the Studio folder, then retry.")
    if not 0 < len(b) <= 25000000 or (not file and len(b) != 448 * 448 * 4):
        raise ValueError("Invalid preview size")
    with _lock:
        if _idle:
            _idle.cancel()
        _idle = None
        if _worker is None or _worker.poll() is not None:
            release()
            import hardware

            threads = hardware.current()[2]["threads"]
            _worker = subprocess.Popen(
                [
                    str(executable),
                    "-I",
                    str(Path(__file__).resolve()),
                    "serve",
                    str(threads),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        p = _worker
        timeout = threading.Timer(120, p.kill)
        timeout.daemon = True
        timeout.start()
        try:
            p.stdin.write(bytes([int(file) | (2 if profile else 0)]) + len(b).to_bytes(4, "big"))
            p.stdin.write(b)
            p.stdin.flush()
            reply = json.loads(p.stdout.readline())
        except (OSError, ValueError):
            release()
            raise ValueError(
                "Tagger stopped or timed out. Check memory and setup."
            ) from None
        finally:
            timeout.cancel()
        _idle = threading.Timer(30, lambda: release(threading.current_thread()))
        _idle.daemon = True
        _idle.start()
        if "error" in reply:
            raise ValueError(reply["error"])
        result = reply["result"]
        return result if file or characters else result["raw"]



# Optional local second opinion. No upstream Python code is executed.
prompt_revision = "640f50c006c31182cebf2ad281af5da9c1d08dc0"
prompt_root = root.parent / "image2prompt"
prompt_model = prompt_root / prompt_revision
prompt_keys = ("general_tags", "character_tags", "copyright_tags")
prompt_files = {
    "config.json": "137bf1846d31c6a192563742fe779d4cdc70ace03f89c8ab75853bb1bd980011",
    "generation_config.json": "774d3ef576350368f17c9d5840e58b45b6f96e1027d614c7a086e38a07bb1897",
    "inference_config.json": "52496bd91e81ff8f5dfdb2edc8b9985563af531a7db3c5250473033a36f1c2da",
    "processor_config.json": "04920fe4d2d3491ed36e324231199cf5c1576fa41a34e0eff432bbe1e86ce5d8",
    "tokenizer.json": "06b9509352d2af50381ab2247e083b80d32d5c0aba91c272ca9ff729b6a0e523",
    "tokenizer_config.json": "2a364f7d378ea19bdeedb7ab23b3f57d661a8aca282532a6d8e9e38d2252d740",
    "chat_template.jinja": "273d8e0e683b885071fb17e08d71e5f2a5ddfb5309756181681de4f5a1822d80",
    "LICENSE": "bbedc3fda3305820b977265f01b8619d87570a6739de3a5582c3464840f1e57a",
    "model.safetensors": "8e7b265c171b46ee7e3dd4809b3b1cfc933c40cbdbe5c976f499e654daa0be3b",
}


def prompt_payload(text):
    data = json.loads(text)
    if not isinstance(data, dict) or set(data) != set(prompt_keys):
        raise ValueError("Unexpected Image2Prompt output.")
    result = {}
    for key in prompt_keys:
        values = data[key]
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise ValueError("Invalid tag list.")
        result[key] = list(dict.fromkeys(
            t.strip() for v in values for t in v.split(",") if t.strip()
        ))
    if not result["general_tags"]:
        raise ValueError("No suggestions for this image.")
    return result


def compact_text(model, torch):
    # Store linear projections in signed bytes for CPU inference only.
    class Projection(torch.nn.Module):
        def __init__(self, layer):
            super().__init__()
            w = layer.weight
            q = torch.empty_like(w, dtype=torch.int8)
            scale = torch.empty(w.shape[0], dtype=w.dtype)
            for i in range(0, len(w), 512):
                part = w[i:i+512].float()
                factor = part.abs().amax(1).clamp_min(1e-8)/127
                q[i:i+512] = (part/factor[:,None]).round().clamp(-127,127)
                scale[i:i+512] = factor
            self.register_buffer("weight", q)
            self.register_buffer("scale", scale)
            self.bias = layer.bias

        def forward(self, x):
            flat = x.reshape(-1,x.shape[-1]).to(self.scale.dtype).contiguous()
            out = torch._weight_int8pack_mm(flat, self.weight, self.scale)
            if self.bias is not None:
                out += self.bias
            return out.view(*x.shape[:-1], -1).to(x.dtype)

    for name, child in model.named_modules():
        if "language_model" in name or not name:
            for key, layer in list(child.named_children()):
                if isinstance(layer, torch.nn.Linear) and layer.in_features % 64 == 0:
                    setattr(child, key, Projection(layer))


def prompt_inference(data):
    import io, torch
    from PIL import Image, ImageOps
    from transformers import AutoProcessor, AutoModelForMultimodalLM

    torch.set_num_threads(min(4, os.cpu_count() or 1))
    cuda = torch.cuda.is_available()
    with Image.open(io.BytesIO(data), formats=["JPEG","PNG","WEBP"]) as image:
        if image.width*image.height > 4000000:
            raise ValueError("Image too large.")
        rgb = ImageOps.exif_transpose(image).convert("RGB")
    config = json.loads((prompt_model/"inference_config.json").read_text(encoding="utf8"))
    processor = AutoProcessor.from_pretrained(prompt_model, local_files_only=True,
                                               trust_remote_code=False)
    sizes = config["image_pixels"]
    processor.image_processor.size = dict(shortest_edge=sizes["min"],
                                           longest_edge=sizes["low_vram_max"])
    messages = [
        dict(role="system", content=[dict(type="text", text=config["system_prompt"])]),
        dict(role="user", content=[dict(type="image", image=rgb),
                                   dict(type="text", text=config["user_prompt"])]),
    ]
    inputs = processor.apply_chat_template(messages, tokenize=True, return_tensors="pt",
        return_dict=True, add_generation_prompt=True, enable_thinking=False)
    dtype = torch.float16 if cuda and not torch.cuda.is_bf16_supported() else torch.bfloat16
    with torch.inference_mode():
        model = AutoModelForMultimodalLM.from_pretrained(prompt_model, dtype=dtype,
            local_files_only=True, trust_remote_code=False, attn_implementation="sdpa").eval()
        if cuda:
            model.to("cuda")
        elif hasattr(torch, "_weight_int8pack_mm") and sys.platform != "darwin":
            compact_text(model, torch)
        inputs = inputs.to(model.device)
        output = model.generate(**inputs, do_sample=False, max_new_tokens=384,
            eos_token_id=config["assistant_end_token_id"], pad_token_id=processor.tokenizer.pad_token_id)
        generated = output[0, inputs["input_ids"].shape[-1]:]
        text = processor.decode(generated, skip_special_tokens=True).strip()
        try:
            return prompt_payload(text)
        except ValueError:
            raise SystemExit(42) from None


def prompt_runtime():
    custom = os.environ.get("STUDIO_IMAGE2PROMPT_PYTHON")
    if custom and Path(custom).is_file():
        return Path(custom)
    env = prompt_root / "env"
    local = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if local.is_file() and (env / "ready").is_file():
        return local
    # Reuse the companion ComfyUI environment without installing into it.
    companion = Path.home() / "AI/ComfyUI-CPU/app/.venv"
    for lib in companion.glob("lib/python*/site-packages"):
        if all((lib / package).is_dir() for package in ("torch", "torchvision", "transformers/models/qwen3_5", "PIL", "safetensors")):
            executable = companion / "bin/python"
            if executable.is_file():
                return executable
    return None


def prompt_ready():
    return bool(prompt_runtime()) and all(
        (prompt_model / name).is_file() for name in prompt_files)


def setup_prompt():
    import hashlib, urllib.request, venv
    prompt_model.mkdir(parents=True, exist_ok=True)
    if not prompt_runtime():
        env = prompt_root / "env"
        venv.create(env, with_pip=True)
        exe = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        cmd = [str(exe), "-I", "-m", "pip", "install", "--only-binary=:all:", "--no-cache-dir"]
        cpu = ["--index-url","https://download.pytorch.org/whl/cpu"] if sys.platform != "darwin" else []
        subprocess.run(cmd + cpu + ["torch>=2.6,<3", "torchvision"], check=True)
        subprocess.run(cmd + ["transformers>=5.14.1,<6", "Pillow>=10", "safetensors>=0.5"], check=True)
        (env / "ready").touch()
    for name, expected in prompt_files.items():
        dest = prompt_model / name
        if dest.is_file():
            with dest.open("rb") as f:
                digest = hashlib.sha256()
                for block in iter(lambda: f.read(1048576), b""):
                    digest.update(block)
                if digest.hexdigest() == expected:
                    continue
        print("Downloading", name, flush=True)
        url = "https://huggingface.co/damoncao/Anime_Image2Prompt/resolve/" + prompt_revision + "/" + name
        digest = hashlib.sha256()
        tmp = dest.with_name(dest.name + ".part")
        with urllib.request.urlopen(url, timeout=120) as r, tmp.open("wb") as f:
            for block in iter(lambda: r.read(1048576), b""):
                digest.update(block)
                f.write(block)
        if digest.hexdigest() != expected:
            tmp.unlink(missing_ok=True)
            raise ValueError("Download verification failed.")
        tmp.replace(dest)


_prompt_lock = threading.Lock()
_prompt_job = None


def stop_prompt():
    with _prompt_lock:
        if _prompt_job is not None and _prompt_job.poll() is None:
            _prompt_job.terminate()


atexit.register(stop_prompt)


def prompt_action(st, request):
    global _prompt_job
    import base64
    op = request["action"]
    if op == "promptStatus":
        return dict(ready=prompt_ready(), busy=_prompt_job is not None)
    if op == "promptStop":
        stop_prompt()
        return {}
    setup = op == "promptSetup"
    if not setup and not prompt_ready():
        raise ValueError("Set up Image2Prompt first.")
    data = b"" if setup else base64.b64decode(request["image"], validate=True)
    if not setup and not 0 < len(data) <= 780000:
        raise ValueError("Choose a smaller reference.")
    if not st.inference.acquire(False):
        raise ValueError("The tagger is working. Pause its queue or wait and retry.")
    try:
        with st.lock:
            if st.state["busy"]:
                raise ValueError("Wait for the current render to finish.")
        release()
        exe = sys.executable if setup else str(prompt_runtime())
        mode = "prompt-setup" if setup else "prompt"
        env = dict(os.environ, HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                   TRANSFORMERS_OFFLINE="1", MALLOC_ARENA_MAX="2")
        with _prompt_lock:
            proc = _prompt_job = subprocess.Popen(
                [exe, "-I", "-B", str(Path(__file__).resolve()), mode],
                env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            output, err = proc.communicate(data, timeout=3600 if setup else 600)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise ValueError("Image2Prompt timed out. Check available memory or the download.") from None
        if proc.returncode:
            if setup:
                raise ValueError("Setup failed or stopped. Check space and network, then retry.")
            if proc.returncode == 42:
                raise ValueError("Image2Prompt returned incomplete or invalid tags. Draft unchanged. Try the standard tagger or another reference.")
            raise ValueError("Image2Prompt stopped. Check available memory and runtime compatibility.")
        return dict(ready=prompt_ready()) if setup else prompt_payload(output)
    finally:
        with _prompt_lock:
            _prompt_job = None
        st.inference.release()


if __name__ == "__main__":
    if sys.argv[1:] == ["prompt-setup"]:
        setup_prompt()
    elif sys.argv[1:] == ["prompt"]:
        print(json.dumps(prompt_inference(sys.stdin.buffer.read(1000000))))
    elif sys.argv[1:2] == ["serve"]:
        serve()
    elif sys.argv[1:] == ["setup"]:
        setup()
