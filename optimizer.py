"""Persistent paired experiments. Store measurements and settings, never source images."""

import base64, contextlib, hashlib, json, os, secrets, shutil, sqlite3, subprocess, sys, threading, time
from pathlib import Path
from statistics import median, mean
import vision

root = Path.home() / ".local/share/illustration-studio-dev/optimization"
mutex = threading.RLock()
running = None


@contextlib.contextmanager
def database():
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with contextlib.closing(
        sqlite3.connect(root / "studies.sqlite", timeout=5)
    ) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS studies(id TEXT PRIMARY KEY,name TEXT,data TEXT)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS votes(file TEXT PRIMARY KEY,v INTEGER)")
        db.execute("BEGIN IMMEDIATE")
        yield db


def load(db, key):
    row = db.execute("SELECT data FROM studies WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError("Choose a saved experiment.")
    return json.loads(row[0])


def save(db, s):
    db.execute(
        "INSERT OR REPLACE INTO studies VALUES(?,?,?)",
        (s["id"], s["name"], json.dumps(s, allow_nan=False)),
    )


def votes(db):
    return dict(db.execute("SELECT file,v FROM votes"))


def profile(rows):
    def stats(values):
        if not values:
            raise ValueError("No eyes detected. Add clear anime faces.")
        cols = list(zip(*values))
        if len(cols) != 8:
            raise ValueError("Invalid measurements")
        return [
            [median(c), 0.035 + median(abs(v - median(c)) for v in c)] for c in cols
        ]

    good = [r for r in rows if r.get("eyes") and r.get("face")]
    return dict(
        count=len(good),
        frame=stats([r["frame"] for r in good]),
        face=stats([r["face"] for r in good]),
        eyes=stats([v for r in good for v in r["eyes"]]),
    )


def grade(ref, r, weights):
    def score(name, f):
        return (
            round(
                100
                / (
                    1
                    + mean(
                        abs(v - center) / spread
                        for v, (center, spread) in zip(f, ref[name])
                    )
                ),
                2,
            )
            if f
            else 0
        )

    eyes = [score("eyes", v) for v in r["eyes"]]
    face = score("face", r.get("face"))
    frame = score("frame", r["frame"])
    eye = (mean(eyes) + min(eyes)) / 2 if eyes else 0
    total = sum(a * b for a, b in zip(weights, [eye, face, frame])) / sum(weights)
    return dict(
        points=round(total, 2),
        eyes=eyes,
        face=face,
        frame=frame,
        boxes=r["boxes"],
        faceBox=r.get("faceBox"),
    )


def plan(s, recipe, seed):
    p = dict(s["base"], seed=seed)
    extras = [s["lines"][i] for i in recipe["tags"]]
    p.update(
        positive=", ".join([p["positive"]] + extras),
        cfg=recipe["cfg"],
        label="Round "
        + str(s["round"] + 1)
        + " · "
        + ("Candidate" if recipe != s["best"] else "Leader"),
    )
    return p


def preference(s, recipe, ratings):
    vals = [ratings.get(r["file"], 0) for r in s["items"] if r["recipe"] == recipe]
    votes_only = [v for v in vals if v]
    return sum(votes_only) / (1 + len(votes_only))


def choice(s, ratings=None):
    # Change exactly one prompt line or CFG step. Try untested neighbors first.
    b = s["best"]
    candidates = []
    for i in range(len(s["lines"])):
        tags = sorted(set(b["tags"]) ^ {i})
        if len(tags) <= 3:
            candidates.append(dict(tags=tags, cfg=b["cfg"]))
    for sign in [1, -1]:
        cfg = round(b["cfg"] + sign * s["step"], 2)
        if 0 <= cfg <= 30 and cfg != b["cfg"] and abs(cfg - s["base"]["cfg"]) <= 1.51:
            candidates.append(dict(tags=b["tags"], cfg=cfg))
    if not candidates:
        raise ValueError("Add a variation or enable CFG changes.")
    tested = [r["recipe"] for r in s["items"]]
    return min(
        candidates,
        key=lambda c: (
            tested.count(c)
            - (preference(s, c, ratings or {}) if s["influence"] else 0),
            max([i for i, v in enumerate(tested) if v == c], default=-1),
        ),
    )


def decide(s, ratings):
    rows = s["pending"]
    a, b = rows[::2], rows[1::2]

    def points(row):
        rating = ratings.get(row["file"], 0)
        return (
            row["points"]
            + (rating or preference(s, row["recipe"], ratings) * 0.5) * s["influence"]
        )

    aa, bb = map(lambda group: round(mean(map(points, group)), 2), (a, b))
    ok = all(len(r["eyes"]) == 2 for r in b)
    reason = "Kept leader"
    if not ok:
        reason = "Missing eye detection"
    elif s["influence"] and any(ratings.get(r["file"]) == -1 for r in b):
        reason = "Passed in review"
    elif bb > aa + s["margin"] and all(
        points(y) >= points(x) - s["margin"] for x, y in zip(a, b)
    ):
        s["best"] = s["next"]
        reason = "Promoted candidate"
    s["log"].append(
        dict(candidate=s["next"], leaderScore=aa, candidateScore=bb, decision=reason)
    )
    s["round"] += 1
    s["pending"] = []
    s["next"] = None


def guard():
    if shutil.disk_usage(root).free < 2 * 1024**3:
        raise ValueError("Less than 2 GiB free.")
    if sys.platform.startswith("linux"):
        files = list(Path("/sys/class/power_supply").glob("BAT*/status"))
        if any(f.read_text().strip() == "Discharging" for f in files):
            raise ValueError("On battery. Reconnect power and resume.")
        for t in Path("/sys/class/thermal").glob("thermal_zone*/type"):
            if (
                t.read_text().strip() in ("x86_pkg_temp", "cpu-thermal")
                and int(t.with_name("temp").read_text()) >= 90000
            ):
                raise ValueError("CPU at 90 °C or higher. Cool down and resume.")
        if (
            int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])
            < 350000
        ):
            raise ValueError("Low available memory. Free memory and resume.")
    elif os.name == "nt":
        import ctypes

        power = ctypes.create_string_buffer(12)
        if ctypes.windll.kernel32.GetSystemPowerStatus(power) and power.raw[0] == 0:
            raise ValueError("Reconnect power and resume.")


@contextlib.contextmanager
def awake():
    proc = None
    try:
        if sys.platform.startswith("linux") and shutil.which("systemd-inhibit"):
            proc = subprocess.Popen(
                [
                    "systemd-inhibit",
                    "--what=idle:sleep",
                    "--why=Studio optimization",
                    "--mode=block",
                    "cat",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if os.name == "nt":
            import ctypes

            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        yield
    finally:
        if proc:
            proc.stdin.close()
        if os.name == "nt":
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


def exclusive():
    handle = (root / "runner.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle
    except OSError:
        handle.close()
        raise ValueError("Another Studio is optimizing. Finish its run first.")


def run(st, s, batches, hours, lease=None):
    global running
    deadline = time.time() + hours * 3600
    end = s["round"] + batches
    message = "Batch limit reached"
    try:
        with awake():
            with mutex:
                detector = getattr(action, "detector", None) or vision.Detector()
                if hasattr(action, "detector"):
                    del action.detector
            while s["round"] < end:
                while (
                    st.state["paused"]
                    and not st.state["stop"]
                    and time.time() < deadline
                ):
                    time.sleep(1)
                if st.state["stop"] or time.time() >= deadline:
                    message = "Stopped" if st.state["stop"] else "Time limit reached"
                    break
                guard()
                if s["next"] is None:
                    with database() as db:
                        ratings = votes(db)
                        revise(s, ratings)
                        s["next"] = choice(s, ratings)
                i = len(s["pending"])
                seed = (s["base"]["seed"] + 2 * s["round"] + i // 2) % (2**53)
                recipe = s["next"] if i % 2 else s["best"]
                p = plan(s, recipe, seed)
                p["label"] += f" · {i+1}/4"
                with st.lock:
                    st.state["optimization"] = dict(
                        batch=s["round"] + 1,
                        limit=end,
                        position=i + 1,
                        deadline=deadline,
                        start=time.time(),
                    )
                count = len(st.state["items"])
                st.worker([p], managed=True, deadline=deadline)
                if len(st.state["items"]) == count:
                    message = "Stopped before submitting"
                    break
                item = st.state["items"][-1]
                with st.lock:
                    st.state["msg"] = "Scoring face and eyes"
                data = st.api(
                    "view?"
                    + st.parse.urlencode(
                        dict(
                            filename=item["file"],
                            subfolder="IllustrationStudioDev",
                            type="output",
                        )
                    ),
                    binary=True,
                )
                result = grade(s["profile"], detector.measure(data), s["weights"])
                r = dict(**item, **result, recipe=recipe)
                s["items"].append(r)
                s["pending"].append(r)
                with database() as db:
                    if len(s["pending"]) == 4:
                        decide(s, votes(db))
                    save(db, s)
    except Exception as exc:
        message = "Stopped · " + str(exc)
    finally:
        try:
            with database() as db:
                s["message"] = message
                save(db, s)
        finally:
            with st.lock:
                if lease:
                    lease.close()
                st.state.pop("optimization", None)
                running = None
                st.state.update(
                    busy=False, paused=False, stop=False, job=None, msg=message
                )


def action(st, d):
    global running
    a = d["action"]
    key = d.get("key")
    if a == "optMeasure":
        if st.state["busy"]:
            raise ValueError("Wait for the active render.")
        with mutex:
            if not hasattr(action, "detector"):
                action.detector = vision.Detector()
            return action.detector.measure(base64.b64decode(d["image"], validate=True))
    if a == "optState":
        with database() as db:
            names = list(db.execute("SELECT id,name FROM studies ORDER BY rowid DESC"))
            s = load(db, key or (names[0][0] if names else None)) if names else None
            if s and s["message"] == "Running" and running != s["id"]:
                s["message"] = "Interrupted · resume when ready"
            return dict(
                names=names,
                study=s,
                votes=votes(db),
                running=running,
                local=(root / "reference.json").exists(),
            )
    if a == "optVote":
        file = d["file"]
        v = d["vote"]
        if not isinstance(file, str) or len(file) > 512 or v not in (-1, 0, 1):
            raise ValueError("Invalid vote.")
        with database() as db:
            if v:
                db.execute("INSERT OR REPLACE INTO votes VALUES(?,?)", (file, v))
            else:
                db.execute("DELETE FROM votes WHERE file=?", (file,))
            for (code,) in list(db.execute("SELECT id FROM studies")):
                if running == code:
                    continue
                record = load(db, code)
                if any(r["file"] == file for r in record["items"][-4:]):
                    revise(record, votes(db))
                    save(db, record)
        return {}
    if a not in ("optStart", "optResume"):
        raise ValueError("Unknown optimizer action")
    hours = float(d["hours"])
    batches = d["batches"]
    if type(batches) != int or not 1 <= batches <= 24 or not 0.25 <= hours <= 24:
        raise ValueError("Use 1–24 batches and 0.25–24 hours.")
    with database() as db:
        if a == "optResume":
            s = load(db, key)
        else:
            lines = list(
                dict.fromkeys(x.strip() for x in d["lines"].splitlines() if x.strip())
            )
            if len(lines) > 32 or any(len(x) > 350 for x in lines):
                raise ValueError("Use up to 32 variations of 350 characters each.")
            weights = d["weights"]
            if (
                len(weights) != 3
                or not all(0 <= v <= 100 for v in weights)
                or not sum(weights)
            ):
                raise ValueError("Set positive scoring weights.")
            if (
                not 0 <= d["step"] <= 1
                or not 0 <= d["influence"] <= 25
                or not 0 <= d["margin"] <= 10
            ):
                raise ValueError("Check optimizer settings.")
            if d.get("saved"):
                ref = load(db, d["saved"])["profile"]
            elif d.get("local"):
                ref = json.loads((root / "reference.json").read_text())
            else:
                ref = profile(d["measurements"])
            s = dict(
                id=secrets.token_hex(10),
                name=d["name"].strip()[:80] or "Study",
                base=d["base"],
                profile=ref,
                lines=lines,
                weights=weights,
                step=d["step"],
                margin=d["margin"],
                influence=d["influence"],
                round=0,
                best=dict(tags=[], cfg=d["base"]["cfg"]),
                pending=[],
                next=None,
                log=[],
                items=[],
            )
            choice(s)
    queue = st.api("queue")
    if queue["queue_running"] or queue["queue_pending"]:
        raise ValueError("ComfyUI is busy. Wait until its current queue finishes.")
    opts = st.options()
    st.validate(s["base"], opts)
    if (
        len(s["base"]["positive"])
        + sum(sorted([len(l) + 2 for l in s["lines"]], reverse=True)[:3])
        > 8000
    ):
        raise ValueError("Shorten the prompt.")
    guard()
    with st.lock:
        if st.state["busy"] or st.inference.locked():
            raise ValueError("Studio is already working.")
        lease = exclusive()
        with database() as db:
            if a == "optResume":
                s = load(db, key)
            s["message"] = "Running"
            save(db, s)
        running = s["id"]
        st.state.update(
            busy=True,
            paused=False,
            stop=False,
            msg="Preparing paired tests",
            project=d.get("project"),
        )
        threading.Thread(
            target=run, args=(st, s, batches, hours, lease), daemon=True
        ).start()
    return dict(key=s["id"])


def archived(name):
    if not name.endswith(".png"):
        return None
    with database() as db:
        for (data,) in db.execute("SELECT data FROM studies"):
            for row in json.loads(data)["items"]:
                if row["id"] + ".png" == name:
                    return row
    return None


def revise(s, ratings):
    # Only the most recent completed round may be reconsidered between batches.
    if not s["round"] or s["pending"] or s.get("next") is not None:
        return
    s["pending"] = s["items"][-4:]
    s["best"] = s["pending"][0]["recipe"]
    s["next"] = s["log"].pop()["candidate"]
    s["round"] -= 1
    decide(s, ratings)
