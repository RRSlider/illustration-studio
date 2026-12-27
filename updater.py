"""Dev desktop only. Fetch fixed runtime files from the pinned development tip."""

import hashlib, io, json, os, re, subprocess, sys, tempfile, threading, zipfile
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://api.github.com/repos/RRSlider/illustration-studio"
ARCHIVE = "https://codeload.github.com/RRSlider/illustration-studio/zip/"
FILES = "desktop.py batch.py updater.py hardware.py gallery_sources.py optimizer.py postcheck.py projects.py studio.py tagger.py train_project.py vision.py index.html projects.js studio-icon.svg".split()
BASE = Path(__file__).resolve().parent.parent
CURRENT = Path(__file__).resolve().parent
lock = threading.Lock()
status = "Checks run at startup and every six hours."
busy = False


def fetch(url, limit=2000000):
    with urlopen(
        Request(url, headers={"User-Agent": "IllustrationStudioDev/1"}), timeout=20
    ) as r:
        if r.url != url:
            raise ValueError("Unexpected redirect")
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Oversized response")
    return data


def config(base):
    try:
        return json.loads((base / "updates.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def write(base, data):
    with tempfile.NamedTemporaryFile(dir=base, delete=False, mode="w") as f:
        json.dump(data, f)
    os.replace(f.name, base / "updates.json")


def folder(base, name):
    if not re.fullmatch(r"(?:app|optimizer-app|build-[a-f0-9]{40})", name or ""):
        raise ValueError("Unknown desktop build")
    return base / name


def extract(archive, tree, sha, dest):
    entries = {
        e["path"]: e["sha"] for e in tree if e.get("mode") in ("100644", "100755")
    }
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for name in FILES:
            info = z.getinfo(f"illustration-studio-{sha}/{name}")
            if info.file_size > 8000000:
                raise ValueError("Oversized file")
            data = z.read(info)
            blob = b"blob " + str(len(data)).encode() + b"\0" + data
            if hashlib.sha1(blob).hexdigest() != entries.get(name):
                raise ValueError("File mismatch")
            if name.endswith(".py"):
                compile(data, name, "exec")
            (dest / name).write_bytes(data)


def verify(directory):
    env = dict(
        os.environ,
        QT_QPA_PLATFORM="offscreen",
        QT_QUICK_BACKEND="software",
        QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu",
        PYTHONDONTWRITEBYTECODE="1",
    )
    subprocess.run(
        [sys.executable, str(directory / "desktop.py"), "--self-test"],
        cwd=directory,
        env=env,
        timeout=60,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def check(manual=False):
    global status, busy
    if not lock.acquire(False):
        return
    try:
        cfg = config(BASE)
        if not manual and not cfg.get("enabled", True):
            return
        busy = True
        status = "Checking development…"
        commit = json.loads(fetch(API + "/commits/development"))
        sha = commit["sha"]
        tree = commit["commit"]["tree"]["sha"]
        if not all(re.fullmatch("[a-f0-9]{40}", v) for v in (sha, tree)):
            raise ValueError("Bad revision")
        # A staged Dev build may already include the published revision.
        if cfg.get("devBuild") == CURRENT.name and cfg.get("devBase") == sha:
            status = "Dev build " + CURRENT.name[6:14] + " · includes " + sha[:8]
            return
        if CURRENT.name == "build-" + sha or cfg.get("currentSha") == sha:
            status = "Up to date · " + sha[:8]
            return
        if cfg.get("next") == "build-" + sha:
            status = "Update ready · reopen Dev for " + sha[:8]
            return
        entries = json.loads(fetch(API + "/git/trees/" + tree))["tree"]
        with tempfile.TemporaryDirectory(dir=BASE, prefix="stage-") as tmp:
            stage = Path(tmp) / ("build-" + sha)
            stage.mkdir()
            extract(fetch(ARCHIVE + sha, 16000000), entries, sha, stage)
            if all(
                (CURRENT / n).read_bytes() == (stage / n).read_bytes() for n in FILES
            ):
                cfg["currentSha"] = sha
                cfg.pop("next", None)
                write(BASE, cfg)
                status = "Up to date · " + sha[:8]
                return
            status = "Testing update…"
            verify(stage)
            target = BASE / stage.name
            if not target.exists():
                stage.rename(target)
            elif any(
                (target / n).read_bytes() != (stage / n).read_bytes() for n in FILES
            ):
                raise ValueError("Build folder mismatch")
            cfg["next"] = stage.name
            write(BASE, cfg)
            status = "Update ready · reopen Dev for " + sha[:8]
    except Exception:
        status = "Could not verify an update. Current build kept. Retry from Updates."
    finally:
        busy = False
        lock.release()


def change(enabled, rollback=False):
    if not lock.acquire(False):
        return False
    try:
        cfg = config(BASE)
        cfg["enabled"] = bool(enabled)
        if rollback:
            if not cfg.get("previous"):
                return False
            cfg["next"] = cfg["previous"]
        elif not enabled:
            cfg.pop("next", None)
        write(BASE, cfg)
        return True
    finally:
        lock.release()


def select(base):
    cfg = config(base)
    default = "app" if os.name == "nt" else "optimizer-app"
    current = cfg.get("current", default)
    nxt = cfg.get("next")
    if nxt and (folder(base, nxt) / "desktop.py").is_file():
        previous = cfg.get("previous")
        cfg.update(current=nxt, previous=current)
        cfg.pop("currentSha", None)
        cfg.pop("next", None)
        write(base, cfg)
        current = nxt
        if (
            previous
            and previous.startswith("build-")
            and previous not in (nxt, cfg["previous"])
        ):
            # Only discard files owned by this updater in a retired version.
            old = folder(base, previous)
            for name in FILES:
                try:
                    (old / name).unlink(missing_ok=True)
                except OSError:
                    pass
            try:
                old.rmdir()
            except OSError:
                pass
    target = folder(base, current)
    return target if (target / "desktop.py").is_file() else base / default


if __name__ == "__main__" and Path(__file__).name == "launch.py":
    app = select(Path(__file__).resolve().parent)
    os.chdir(app)
    os.environ["STUDIO_DEV_LAUNCHED"] = "1"
    os.execv(
        sys.executable, [sys.executable, "-B", str(app / "desktop.py"), *sys.argv[1:]]
    )
