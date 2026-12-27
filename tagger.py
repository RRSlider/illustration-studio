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
    pixels = np.asarray(Image.fromarray(area).resize((160, 160)), dtype=np.float32)/255
    lum = .299*pixels[:,:,0] + .587*pixels[:,:,1] + .114*pixels[:,:,2]
    chroma = np.ptp(pixels, axis=2)
    rim = np.concatenate((lum[:24].ravel(), lum[:, :24].ravel(), lum[:, -24:].ravel()))
    gradient = np.hypot(*np.gradient(lum))
    return detail, dict(contrast=float(lum.std()), color=float(chroma.mean()),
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
        dict(raw=raw, preview=base64.b64encode(preview.getvalue()).decode())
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


if __name__ == "__main__":
    if sys.argv[1:2] == ["serve"]:
        serve()
    elif sys.argv[1:] == ["setup"]:
        setup()
