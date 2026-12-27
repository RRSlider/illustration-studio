"""Run inside an exported Studio project using the target sd-scripts environment."""

from pathlib import Path
import argparse, json, subprocess, sys, datetime, importlib.util

ROOT = Path(__file__).resolve().parent


def settings(root):
    cfg = json.loads((root / "training.json").read_text(encoding="utf8"))
    if cfg.get("target","style") not in ("style", "character"):
        raise ValueError("Unknown training target")
    if cfg["family"] not in ("SDXL", "SD 1.5") or cfg["precision"] not in (
        "fp16",
        "bf16",
    ):
        raise ValueError("Unknown model family or precision")
    for k, lo, hi in [
        ("size", 256, 2048),
        ("batch", 1, 64),
        ("steps", 1, 1000000),
        ("rank", 1, 512),
        ("alpha", 1, 512),
        ("seed", 0, 2147483647),
        ("save", 1, 1000000),
    ]:
        if type(cfg[k]) is not int or not lo <= cfg[k] <= hi:
            raise ValueError("Check " + k)
    if cfg["size"] % 64:
        raise ValueError("Resolution must be divisible by 64")
    if type(cfg["rate"]) not in (int, float) or not 0 < cfg["rate"] <= 0.1:
        raise ValueError("Check learning rate")
    return cfg


def dataset(root):
    import hashlib

    seen = set()
    count = 0
    for split in ["train", "holdout"]:
        for image in sorted((root / split).glob("*")):
            if image.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                continue
            if image.is_symlink() or not image.stat().st_size:
                raise ValueError("Invalid file " + image.name)
            with image.open("rb") as f:
                h = hashlib.sha256()
                for b in iter(lambda: f.read(1048576), b""):
                    h.update(b)
            if h.digest() in seen:
                raise ValueError("Duplicate image " + image.name)
            seen.add(h.digest())
            if split == "train":
                if not image.with_suffix(".txt").read_text(encoding="utf8").strip():
                    raise ValueError("Missing caption " + image.name)
                count += 1
    if not count:
        raise ValueError("Add training images first.")
    print(f"{count} training images and {len(seen)-count} held out.")
    return count


def command(c, trainer, checkpoint, run):
    target = "sdxl_train_network.py" if c["family"] == "SDXL" else "train_network.py"
    script = trainer / target
    if not script.is_file():
        raise ValueError(f"Cannot find {target} in sd-scripts.")
    if not checkpoint.is_file() or checkpoint.suffix.lower() != ".safetensors":
        raise ValueError("Choose a local .safetensors base checkpoint.")
    args = [
        sys.executable,
        "-m",
        "accelerate.commands.launch",
        "--num_processes",
        "1",
        "--num_machines",
        "1",
        "--num_cpu_threads_per_process",
        "1",
        "--mixed_precision",
        c["precision"],
        str(script),
        "--pretrained_model_name_or_path",
        str(checkpoint),
        "--dataset_config",
        str(run / "dataset.toml"),
        "--output_dir",
        str(run),
        "--output_name",
        "studio_" + c["target"] if "target" in c else "studio_lora",
        "--save_model_as",
        "safetensors",
        "--network_module",
        "networks.lora",
        "--network_dim",
        str(c["rank"]),
        "--network_alpha",
        str(c["alpha"]),
        "--learning_rate",
        str(c["rate"]),
        "--max_train_steps",
        str(c["steps"]),
        "--save_every_n_steps",
        str(c["save"]),
        "--seed",
        str(c["seed"]),
        "--mixed_precision",
        c["precision"],
        "--optimizer_type",
        "AdamW",
        "--network_train_unet_only",
        "--gradient_checkpointing",
        "--sdpa",
        "--cache_latents",
    ]
    if c["family"] == "SDXL":
        args += ["--no_half_vae", "--cache_text_encoder_outputs"]
    return args


def config_text(c, root):
    return (
        "[[datasets]]\nresolution = "
        + str(c["size"])
        + "\nbatch_size = "
        + str(c["batch"])
        + "\nenable_bucket = true\nbucket_reso_steps = 64\n[[datasets.subsets]]\nimage_dir = "
        + json.dumps((root / "train").as_posix(), ensure_ascii=False)
        + '\ncaption_extension = ".txt"\nnum_repeats = 1\n'
    )



# The GPU runner lives in the private ZIP. No training commands are run by the UI.
import hashlib, math, os, re, shutil, signal, tempfile, time, uuid
from statistics import mean
from urllib import request, parse


def validate_adaptive(c):
    a = c["adaptive"]
    for k, lo, hi in (("rounds",1,100), ("patience",1,100), ("keep",1,20),
                      ("seeds",1,8), ("final",1,10000), ("port",1,65535),
                      ("maxSize",256,2048), ("maxRank",1,512), ("renderSteps",1,100)):
        if type(a[k]) is not int or not lo <= a[k] <= hi:
            raise ValueError("Check adaptive " + k)
    for k, lo, hi in (("hours",.1,168), ("gain",0,100), ("strength",.01,2), ("cfg",0,30)):
        if type(a[k]) not in (float,int) or not lo <= a[k] <= hi:
            raise ValueError("Check adaptive " + k)
    if len(a["weights"]) != 3 or not all(type(x) in (int,float) and 0<=x<=100 for x in a["weights"]) or not sum(a["weights"]):
        raise ValueError("Check Quality Lab weights.")
    if not isinstance(a["negative"],str) or any(type(a[k]) is not bool for k in ("rollback","resume")):
        raise ValueError("Check adaptive options.")
    if not isinstance(a["prompts"],list) or not 1<=len(a["prompts"])<=8 or not all(isinstance(x,str) and x.strip() for x in a["prompts"]):
        raise ValueError("Use one to eight evaluation prompts.")
    if a["maxSize"]%64 or c["size"]>a["maxSize"] or c["rank"]>a["maxRank"]:
        raise ValueError("Check the resolution and rank limits against Training settings.")
    if not set(a["tune"]) <= {"rate","steps","rank","size","face","eyes","balance","captions"}:
        raise ValueError("Unknown adaptive setting.")
    if not a["tune"]:
        raise ValueError("Allow at least one adaptive setting.")
    return a


def files_in(root, split):
    return [f for f in sorted((root/split).glob("*")) if f.suffix.lower() in (".png",".jpg",".jpeg",".webp")]


def picture_key(data):
    from PIL import Image, ImageOps
    import io
    with Image.open(io.BytesIO(data)) as im:
        if im.width*im.height > 40000000:
            raise ValueError("Image above 40 megapixels.")
        grey = ImageOps.exif_transpose(im).convert("L").resize((9,8)).tobytes()
    return tuple(grey[i] for i in range(72) if i%9!=8), sum(1<<i for i in range(72) if i%9!=8 and grey[i]>grey[i+1])


def similar(key, others):
    return any((key[1]^bits).bit_count()<=6 and sum(abs(x-y) for x,y in zip(key[0],grey))<=1445
               for grey,bits in others)


def split_art(root, count):
    train = files_in(root,"train")
    hold = files_in(root,"holdout")
    if len(hold)<=count:
        raise ValueError("Reserve at least one tuning image plus the final holdouts.")
    # Stable split. Final images never enter the adaptive objective.
    return train, hold[:-count], hold[-count:]


def references(detector, paths, weights, training_keys):
    import vision
    measured, keys = [], []
    for path in paths:
        data = path.read_bytes()
        fp = picture_key(data)
        if similar(fp, training_keys+keys):
            print("Excluded similar holdout", path.name, flush=True)
            continue
        row = vision.inspect_art(detector,data)["quality"]
        if all(row[k] or not w for k,w in zip(("eyes","face","frame"),weights)):
            keys.append(fp)
            measured.append(row)
    if not measured:
        raise ValueError("No distinct usable originals in this split. Check eye visibility and training overlap.")
    return vision.quality_profile(measured), keys


def prepare_round(detector, paths, folder, recipe, trigger):
    from PIL import Image, ImageOps
    dest = folder/"train"
    dest.mkdir()
    seen = []
    for i,path in enumerate(paths):
        data = path.read_bytes()
        if recipe["balance"]:
            key = picture_key(data)
            if similar(key, seen):
                continue
            seen.append(key)
        caption = path.with_suffix(".txt").read_text(encoding="utf8").strip()
        if recipe["captions"]:
            tags = list(dict.fromkeys(t.strip() for t in caption.split(",") if t.strip()))
            if recipe["captions"]==2 and len(tags)>1:
                head = int(bool(trigger) and tags[0]==trigger)
                tags = tags[:head]+list(reversed(tags[head:]))
            caption = ", ".join(tags) or caption
        shutil.copyfile(path, dest/path.name)
        (dest/path.with_suffix(".txt").name).write_text(caption,encoding="utf8")
        if not (recipe["face"] or recipe["eyes"]):
            continue
        result = detector.measure(data)
        if not result.get("faceBox"):
            continue
        with Image.open(path) as source:
            im = ImageOps.exif_transpose(source).convert("RGB")
        for region, boxes in (("face",[result["faceBox"]]),("eyes",result["boxes"])):
            if not boxes or not recipe[region]:
                continue
            x,y,X,Y = min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)
            pad = .18 if region=="face" else .35
            dx,dy=(X-x)*pad,(Y-y)*pad
            rect = [round(v*s) for v,s in zip((max(0,x-dx),max(0,y-dy),min(1,X+dx),min(1,Y+dy)),im.size*2)]
            if min(rect[2]-rect[0],rect[3]-rect[1])<48:
                continue
            label = "close-up, face" if region=="face" else "extreme close-up, eyes"
            for j in range(recipe[region]):
                name = f"detail_{i}_{region}_{j}"
                im.crop(rect).save(dest/(name+".png"))
                (dest/(name+".txt")).write_text(", ".join(filter(None,[trigger,label])),encoding="utf8")


def next_recipe(c, history):
    a = c["adaptive"]
    starting = {k:c[k] for k in ("steps","size","rank","alpha","rate")}
    starting.update(face=0,eyes=0,balance=False,captions=0)
    if not history:
        return starting, "Starting settings"
    valid = [r for r in history if r["score"] is not None]
    parent = max(valid,key=lambda r:r["score"]) if valid and a["rollback"] else history[-1]
    base = parent["recipe"]
    scores = parent.get("regions",{})
    order = ["rate","steps","rank","size","face","eyes","balance","captions"]
    if not valid or history[-1]["copies"] or history[-1]["repeats"]:
        order = ["balance","steps","rate","captions"]+order
    elif scores:
        order = sorted(("eyes","face"),key=lambda k:scores[k])+order
    # Try controlled alternatives from the incumbent. Never continue a worse
    # optimizer state. Rank changes preserve the alpha/rank ratio.
    variants = {
        "rate":[round(base["rate"]*f,9) for f in (.75,1.25,.5,1.5)],
        "steps":[max(1,round(base["steps"]*f)) for f in (.8,1.2,.6,1.4)],
        "rank":[min(a["maxRank"],base["rank"]*2),max(1,base["rank"]//2)],
        "size":[min(a["maxSize"],base["size"]+128),max(256,base["size"]-128)],
        "face":[1,2,0],"eyes":[1,2,0],"balance":[True,False],"captions":[1,2,0],
    }
    for j in range(4):
        for k in dict.fromkeys(order):
            if k not in a["tune"] or len(variants[k])<=j:
                continue
            candidate = dict(base, **{k:variants[k][j]})
            if k=="rank":
                candidate["alpha"]=min(512,max(1,round(base["alpha"]*candidate[k]/base["rank"])))
            if not (1e-7<=candidate["rate"]<=.1 and candidate["steps"]<=1000000):
                continue
            if not any(candidate==r["recipe"] for r in history):
                return candidate, f"Round {parent['round']} adjusted {k} to {candidate[k]}"
    return None, "No untested settings remain"


def build_preview(model, adapter, prompt, seed, c):
    a = c["adaptive"]
    def node(kind, **inputs):
        return dict(class_type=kind,inputs=inputs)
    size = 768 if c["family"]=="SDXL" else 512
    graph = {"1":node("CheckpointLoaderSimple",ckpt_name=model),
             "2":node("LoraLoader",model=["1",0],clip=["1",1],lora_name=adapter,
                      strength_model=a["strength"],strength_clip=a["strength"]),
             "3":node("CLIPTextEncode",clip=["2",1],text=prompt),
             "4":node("CLIPTextEncode",clip=["2",1],text=a["negative"]),
             "5":node("EmptyLatentImage",width=size,height=size,batch_size=1),
             "6":node("KSampler",model=["2",0],seed=seed,steps=a["renderSteps"],cfg=a["cfg"],
                      sampler_name="euler",scheduler="normal",positive=["3",0],negative=["4",0],
                      latent_image=["5",0],denoise=1.0),
             "7":node("VAEDecode",samples=["6",0],vae=["1",2]),
             "8":node("PreviewImage",images=["7",0])}
    return graph


class LocalQueue:
    def __init__(self, root, checkpoint, port):
        self.folder = root/"models"/"loras"
        self.model = str(checkpoint.relative_to((root/"models"/"checkpoints").resolve()))
        if not self.folder.is_dir():
            raise ValueError("Choose the ComfyUI folder containing models/loras.")
        self.endpoint = f"http://127.0.0.1:{port}/"
        self.client = request.build_opener(request.ProxyHandler({}))

    def call(self, route, data=None, image=False):
        req=request.Request(self.endpoint+route, None if data is None else json.dumps(data).encode(),
                            {"Content-Type":"application/json"})
        with self.client.open(req,timeout=30) as res:
            return res.read(25000000) if image else json.load(res)

    def idle(self):
        state=self.call("queue")
        if state["queue_running"] or state["queue_pending"]:
            raise ValueError("ComfyUI is busy. Finish other jobs and resume this run.")

    def release(self):
        self.idle()
        self.call("free",dict(unload_models=True,free_memory=True))
        time.sleep(3)

    def preview(self, graph, deadline):
        self.idle()
        ident=self.call("prompt",dict(prompt=graph))["prompt_id"]
        while time.monotonic()<deadline:
            h=self.call("history/"+parse.quote(ident,safe="")).get(ident)
            if h:
                images=h.get("outputs",{}).get("8",{}).get("images",[])
                if not images:
                    raise ValueError("ComfyUI could not render a preview. Check its console.")
                return self.call("view?"+parse.urlencode(images[0]),image=True)
            time.sleep(1)
        raise TimeoutError("Time limit reached. The submitted preview may still finish.")


def evaluate_checkpoint(queue, detector, weights_file, c, profile, fingerprints, deadline, final=False):
    import vision
    a=c["adaptive"]
    rows, prints=[],[]
    with tempfile.TemporaryDirectory(prefix="studio-eval-",dir=queue.folder) as slot:
        staged=Path(slot)/"candidate.safetensors"
        shutil.copyfile(weights_file,staged)
        for prompt in a["prompts"]:
            text=prompt
            if c["trigger"] and c["trigger"] not in [s.strip() for s in text.split(",")]:
                text=c["trigger"]+", "+text
            for j in range(a["seeds"]):
                if time.monotonic()>=deadline:
                    raise TimeoutError("Time budget reached.")
                seed=c["seed"]+j+(100000 if final else 0)
                graph=build_preview(queue.model,str(staged.relative_to(queue.folder)),text,seed,c)
                data=queue.preview(graph,deadline)
                row=vision.quality_score(profile,vision.inspect_art(detector,data)["quality"],a["weights"])
                key=picture_key(data)
                row.update(copy=similar(key,fingerprints),repeat=similar(key,prints),seed=seed,prompt=prompt)
                prints.append(key)
                rows.append(row)
    copies=sum(r["copy"] for r in rows)
    repeats=sum(r["repeat"] for r in rows)
    coverage=sum(bool(r["visible"]) for r in rows)
    score=None
    if coverage>=math.ceil(.75*len(rows)) and copies==0 and repeats<len(rows)/2:
        score=round(.8*mean(r["points"] for r in rows)+.2*min(r["points"] for r in rows),2)
    regions={k:round(mean(r[k] for r in rows),2) for k in ("eyes","face","frame")}
    return dict(score=score,regions=regions,copies=copies,repeats=repeats,coverage=coverage,samples=rows)


def train_process(args, trainer, deadline):
    kwargs={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=="nt" else {"start_new_session":True}
    proc=subprocess.Popen(args,cwd=trainer,**kwargs)
    try:
        code=proc.wait(timeout=max(.01,deadline-time.monotonic()))
        if code:
            raise ValueError(f"Trainer exited with code {code}. Check the training log.")
    except (subprocess.TimeoutExpired,KeyboardInterrupt):
        if proc.poll() is None:
            if os.name=="nt":
                subprocess.run(["taskkill","/T","/F","/PID",str(proc.pid)],check=False)
            else:
                os.killpg(proc.pid,signal.SIGTERM)
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGKILL)
            proc.wait()
        raise TimeoutError("Stopped during training. The last completed round is preserved.") from None


def adaptive_run(root, c, trainer, checkpoint, queue, detector):
    a = validate_adaptive(c)
    train, tuning, held = split_art(root, a["final"])
    digest = hashlib.sha256(json.dumps(c,sort_keys=True).encode())
    digest.update(str((str(checkpoint),checkpoint.stat().st_size,checkpoint.stat().st_mtime_ns)).encode())
    for f in train+tuning+held+[p.with_suffix(".txt") for p in train]:
        digest.update(str(f.relative_to(root)).encode())
        digest.update(hashlib.sha256(f.read_bytes()).digest())
    name = digest.hexdigest()[:20] if a["resume"] else uuid.uuid4().hex
    run = root/"runs"/("adaptive-"+name)
    run.mkdir(parents=True,exist_ok=True)
    print("Adaptive results", run, flush=True)
    with (run/".lock").open("a+b") as lock:
        if os.name=="nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        report = run/"report.json"
        state = dict(history=[], retained=[], stale=0, baseline=None, elapsed=0,
                     best=None, reason="", final=None, complete=False)
        if report.exists():
            state = json.loads(report.read_text(encoding="utf8"))
        def path(name):
            if not re.fullmatch(r"round-\d+-[a-f0-9]{32}\.safetensors",name):
                raise ValueError("Invalid saved checkpoint name.")
            return run/name
        for item in state["retained"]:
            f = path(item["file"])
            if f.is_symlink() or not f.is_file():
                raise ValueError("Missing saved checkpoint. Restore it before resuming.")
        start = time.monotonic()-state["elapsed"]
        deadline = start+3600*a["hours"]
        def save():
            state["elapsed"] = time.monotonic()-start
            tmp = run/"report.tmp"
            tmp.write_text(json.dumps(state,indent=2),encoding="utf8")
            tmp.replace(report)
            print("Rounds",len(state["history"]),"Best",state["best"],state["reason"],flush=True)
        if state["complete"]:
            print("Already finished",state["reason"],state["best"])
            return state
        try:
            keys = [picture_key(f.read_bytes()) for f in train]
            profile, extra = references(detector,tuning,a["weights"],keys)
            keys += extra
            check, final_keys = references(detector,held,a["weights"],keys)
            while not state["reason"]:
                n = len(state["history"])+1
                if n>a["rounds"] or state["stale"]>=a["patience"]:
                    state["reason"]="Round limit" if n>a["rounds"] else "Improvement plateau"
                    break
                recipe, why = next_recipe(c,state["history"])
                if recipe is None:
                    state["reason"]=why
                    break
                cfg = dict(c,**recipe)
                print("Round",n,why,flush=True)
                with tempfile.TemporaryDirectory(dir=run) as tmp:
                    folder = Path(tmp)
                    prepare_round(detector,train,folder,recipe,c["trigger"])
                    (folder/"dataset.toml").write_text(config_text(cfg,folder),encoding="utf8")
                    if time.monotonic()+3>=deadline:
                        raise TimeoutError("Time limit")
                    queue.release()
                    train_process(command(cfg,trainer,checkpoint,folder),trainer,deadline)
                    rows = []
                    for f in sorted(folder.glob("studio_*.safetensors")):
                        result = evaluate_checkpoint(queue,detector,f,cfg,profile,keys,deadline)
                        rows.append(dict(result,source=f.name))
                    if not rows:
                        raise ValueError("No saved checkpoints found.")
                    winner = max(rows,key=lambda r:-1 if r["score"] is None else r["score"])
                    score = winner["score"]
                    old = state["retained"]
                    candidates = old+[dict(round=n,source=r["source"],score=r["score"])
                                      for r in rows if r["score"] is not None]
                    keep = sorted(candidates,key=lambda x:-x["score"])[:a["keep"]]
                    for entry in keep:
                        if "file" not in entry:
                            entry["file"]=f"round-{n}-{uuid.uuid4().hex}.safetensors"
                            (folder/entry["source"]).replace(path(entry["file"]))
                    state["history"].append(dict(round=n,recipe=recipe,change=why,checkpoints=rows,
                        **{k:winner[k] for k in ("score","regions","copies","repeats","source")}))
                    baseline = state["baseline"]
                    if score is not None and (baseline is None or (score>baseline and score-baseline>=a["gain"])):
                        state.update(baseline=score,stale=0)
                    else:
                        state["stale"]+=1
                    state.update(retained=keep,best=keep[0] if keep else None)
                    save()
                    for entry in old:
                        if entry not in keep:
                            path(entry["file"]).unlink(missing_ok=True)
            save()
            if state["best"]:
                state["final"]=evaluate_checkpoint(queue,detector,path(state["best"]["file"]),
                    c,check,keys+final_keys,deadline,final=True)
        except TimeoutError as exc:
            if time.monotonic()+3 < deadline:
                save()
                raise
            state["reason"]=str(exc) or "Time limit"
        except BaseException:
            save()
            raise
        state["complete"]=True
        save()
        return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sd-scripts", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument(
        "--start",
        action="store_true",
        help="Begin training after checks. Without this flag only validate.",
    )
    parser.add_argument("--comfy-root",type=Path)
    a = parser.parse_args()
    c = settings(ROOT)
    print("Training target", c.get("target", "legacy LoRA"))
    print("Trigger", c.get("trigger") or "(none)")
    dataset(ROOT)
    if "adaptive" in c:
        split_art(ROOT,validate_adaptive(c)["final"])
    if not (a.sd_scripts and a.checkpoint):
        if a.start or a.sd_scripts or a.checkpoint:
            parser.error("Supply both --sd-scripts and --checkpoint.")
        print("Project structure verified. No GPU needed for this check.")
        return
    trainer = a.sd_scripts.expanduser().resolve()
    run = ROOT / "runs" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    args = command(c, trainer, a.checkpoint.expanduser().resolve(), run)
    if importlib.util.find_spec("accelerate") is None:
        raise ValueError(
            "Activate the sd-scripts Python environment with accelerate installed."
        )
    import torch

    if not torch.cuda.is_available():
        raise ValueError(
            "This launcher requires CUDA-capable PyTorch and a supported GPU."
        )
    if c["precision"] == "bf16" and not torch.cuda.is_bf16_supported():
        raise ValueError("Choose fp16 on this GPU.")
    print("Device", torch.cuda.get_device_name(0))
    print("Confirm the checkpoint family matches", c["family"])
    print(json.dumps(args, indent=2))
    if "adaptive" in c:
        if not a.comfy_root:
            parser.error("Adaptive training needs --comfy-root pointing to the ComfyUI installation.")
        import vision
        queue = LocalQueue(a.comfy_root.expanduser().resolve(),a.checkpoint.expanduser().resolve(),c["adaptive"]["port"])
        queue.idle()
        models = queue.call("object_info/CheckpointLoaderSimple")["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
        if queue.model not in models:
            raise ValueError("Base checkpoint is unavailable in ComfyUI.")
        vision.setup()
        detector = vision.Detector()
        if a.start:
            adaptive_run(ROOT,c,trainer,a.checkpoint.expanduser().resolve(),queue,detector)
            return
    if not a.start:
        print("Checks passed. GPU memory fit is untested. Add --start to train.")
        return
    run.mkdir(parents=True, exist_ok=False)
    (run / "dataset.toml").write_text(config_text(c, ROOT), encoding="utf8")
    (run / "training.json").write_text(json.dumps(c, indent=2), encoding="utf8")
    subprocess.run(args, cwd=trainer, check=True)


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        OSError,
        ImportError,
        subprocess.CalledProcessError,
    ) as e:
        raise SystemExit(str(e))
