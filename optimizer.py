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
        db.execute("CREATE TABLE IF NOT EXISTS pass_reasons(file TEXT PRIMARY KEY,data TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS keep_reasons(file TEXT PRIMARY KEY,data TEXT)")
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


REASONS = {
    "Face": "face facial cheek blush nose mouth smile lips expression chin",
    "Eyes": "eye eyes eyelid eyelids lashes eyelashes iris irises pupil pupils catchlights gaze",
    "Anatomy": "hand hands fingers arm arms leg legs feet foot pose anatomy proportions",
    "Art style": "style lineart line shading rendering highlights outline outlines contours texture",
    "Missing tags": "",
    "Character accuracy": "character hair hairstyle bangs outfit clothing costume accessories ears",
    "Composition": "framing composition view angle background perspective portrait body shot focus crop",
    "Lighting": "light lighting shadows sunlight backlight glow ambient daylight sunset night",
}


def reasons(db, keep=False):
    return {file: json.loads(data) for file, data in db.execute(
        "SELECT file,data FROM keep_reasons" if keep else "SELECT file,data FROM pass_reasons"
    )}


def feedback(s, saved):
    # Count only recent passes from this experiment. Freeze once per paired batch.
    if not s["influence"]:
        return {}
    counts = {}
    for row in s["items"][-32:]:
        for reason in saved.get(row["file"], []):
            counts[reason] = min(3, counts.get(reason, 0) + 1)
    return counts


def keep_examples(s, saved):
    """Freeze item indices, not copies of images, for repeatable batch decisions."""
    examples = {}
    if s["influence"]:
        for i in range(len(s["items"]) - 1, max(-1, len(s["items"]) - 33), -1):
            for reason in saved.get(s["items"][i]["file"], []):
                group = examples.setdefault(reason, [])
                if len(group) < 3:
                    group.append(i)
    return examples


def review_memory(db, s, passes, keeps, freeze=False):
    """Resolve explicit feedback by immutable desktop project id, never title."""
    owner = s.get("project")
    if not owner or not s.get("projectMemory"):
        return feedback(s, passes), keep_examples(s, keeps), 0
    if not s["influence"] or not (passes or keeps):
        return {}, {}, 0

    focus, examples, seen = {}, {}, set()
    for code, data in db.execute("SELECT id,data FROM studies"):
        source = s if code == s["id"] else json.loads(data)
        if source.get("projectMemory") is False or source.get("project") not in (None, owner):
            continue
        for row in source["items"]:
            name = row["file"]
            if row.get("project") != owner or name in seen:
                continue
            if name not in passes and name not in keeps:
                continue
            seen.add(name)
            for reason in passes.get(name, []):
                focus[reason] = min(3, focus.get(reason, 0) + 1)
            for reason in keeps.get(name, []):
                examples.setdefault(reason, []).append(name)
            if freeze and name in keeps:
                # Recipe indices belong to the source. Only match identical accents.
                anchor = {k: row[k] for k in ("face", "frame", "eyes", "points", "reference",
                          "confidence", "faceBox", "features") if k in row}
                lines = [source["lines"][i] for i in row["recipe"]["tags"]]
                anchor["recipe"] = dict(tags=[i for i, line in enumerate(s["lines"]) if line in lines])
                s.setdefault("anchors", {})[name] = anchor
    return focus, examples, len(seen)


def likeness(s, reason, target, row):
    # Compare only the requested property of a kept result.
    def similar(a, b):
        if not a or not b:
            return 0
        return 1 / (1 + mean(abs(x-y) for x, y in zip(a, b)) / .05)

    a, b = target.get("features", {}), row.get("features", {})
    if reason == "Composition" and target.get("faceBox"):
        return similar(target["faceBox"], row.get("faceBox"))
    if a and b:
        if reason == "Eyes" and a["eyes"]:
            if len(a["eyes"]) == len(b["eyes"]):
                return mean(similar(x, y) for x, y in zip(a["eyes"], b["eyes"]))
            return 0
        if reason in ("Face", "Character accuracy") and a.get("face"):
            face = similar(a["face"], b.get("face"))
            if reason == "Face":
                return face
        if reason == "Art style":
            return similar(a["frame"], b["frame"])
        if reason == "Lighting":
            return similar(*[[m["frame"][j] for j in (0, 5, 6)] for m in (a, b)])
    if reason in ("Matched tags", "Character accuracy", "Anatomy"):
        tags = [t for t in s.get("adaptive", {}).get("wanted", [])
                if target.get("confidence", {}).get(t, 0) >= .35
                and (reason == "Matched tags" or
                     set(t.split("_")).intersection(REASONS[reason].split()))]
        if tags:
            return mean(min(1, row["confidence"][t] / target["confidence"][t]) for t in tags)
        if reason == "Character accuracy" and a.get("face") and b:
            return similar(a["face"], b.get("face"))
        # Keep relevant prompt accents without penalizing unrelated changes.
        liked = target["recipe"]
        accents = [i for i in liked["tags"] if reason == "Matched tags" or
                   set(s["lines"][i].lower().replace("_", " ").split())
                   .intersection(REASONS[reason].split())]
        if accents:
            return mean(i in row["recipe"]["tags"] for i in accents)
        return 0
    # Older studies retained regional scores only.
    def score(item):
        if reason == "Eyes":
            return mean(item["eyes"]) if item["eyes"] else 0
        if reason == "Face":
            return item["face"]
        if reason == "Art style":
            return item.get("reference", item["points"])
        return item["frame"]

    return 1 - abs(score(target) - score(row)) / 100


def preservation_cost(s, leader, candidate):
    # A tie costs nothing. Never reward moving further from a liked example.
    losses = []
    for reason, indices in s.get("preserve", {}).items():
        differences = []
        for i in indices:
            example = s["anchors"][i] if isinstance(i, str) else s["items"][i]
            differences.append(likeness(s, reason, example, leader)
                               - likeness(s, reason, example, candidate))
        if isinstance(indices[0], str):
            losses.append(max(0, mean(differences)))
        else:
            losses.extend(max(0, v) for v in differences)
    return min(1, sum(losses)) * s["influence"]


def relevance(s, text, wanted=False):
    if not s["influence"]:
        return 0
    words = set(text.lower().replace("_", " ").replace("-", " ").replace(",", " ").split())
    matches = [
        count for reason, count in s.get("focus", {}).items()
        if words.intersection(REASONS[reason].split()) or (wanted and reason == "Missing tags")
    ]
    return min(1, s["influence"] / 8) * min(3, sum(matches)) / 4


def focused_points(s, row):
    # Blend only measured signals. Body quality and identity have no direct detector.
    focus = s.get("focus", {})
    if not focus or not s["influence"]:
        return row["points"]
    signals = {"Face": row["face"], "Composition": row["frame"],
               "Art style": row.get("reference", row["points"])}
    eyes = row["eyes"]
    signals["Eyes"] = (mean(eyes) + min(eyes)) / 2 if eyes else 0
    if s.get("adaptive"):
        targets = s["adaptive"]["wanted"]
        if targets:
            signals["Missing tags"] = 100 * mean(row["confidence"][t] for t in targets)
        for reason in ("Anatomy", "Character accuracy", "Lighting"):
            tags = [t for t in targets if set(t.split("_")).intersection(REASONS[reason].split())]
            if tags:
                signals[reason] = 100 * mean(row["confidence"][t] for t in tags)
    values = [signals[k] for k, n in focus.items() if k in signals for _ in range(n)]
    if not values:
        return row["points"]
    share = min(.25, s["influence"] / 100 * len(values))
    return row["points"] + share * (mean(values) - row["points"])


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


def canonical(text):
    return "_".join(text.lower().split())


def prompt_tags(text):
    # Only plain comma-separated general tags. Leave nested syntax alone.
    import re

    depth = 0
    for i, part in enumerate(text.split(",")):
        if not depth and re.fullmatch(r"[\w -]+", part):
            yield i, canonical(part)
        depth = max(0, depth + sum(part.count(c) for c in "([{")
                    - sum(part.count(c) for c in ")]}"))


def adaptive_settings(settings, p):
    import csv, tagger, postcheck

    if not all((tagger.root / n).is_file() for n in tagger.files):
        raise ValueError("Run Setup Tagger before using adaptive prompts.")
    with (tagger.root / "selected_tags.csv").open(encoding="utf-8") as f:
        vocab = {r["name"] for r in csv.DictReader(f) if r["category"] == "0"}

    def tags(field):
        return {canonical(x) for x in settings[field].split(",") if x.strip()}

    priority, locked, unwanted = map(tags, ("priority", "locked", "unwanted"))
    for k in ("styleTrigger", "characterTrigger"):
        locked.update(canonical(x) for x in p.get(k, "").split(",") if x.strip())
    wanted, avoid = [
        {t for _, t in prompt_tags(p[k]) if t in vocab}
        for k in ("positive", "negative")
    ]
    missing = (priority - wanted) | (unwanted - vocab)
    if missing:
        raise ValueError("Use supported general tags and include priorities in the positive prompt. Check "
                         + ", ".join(sorted(missing)[:8]))
    avoid |= unwanted
    if wanted & avoid:
        raise ValueError("Both wanted and unwanted: " + ", ".join(sorted(wanted & avoid)))
    targets = wanted | avoid
    if not targets - locked or len(targets) > 120:
        raise ValueError("Use up to 120 general tags with at least one unlocked plain tag.")
    strength, patience, mix = (settings[k] for k in ("strength", "patience", "mix"))
    if (strength not in (5, 10, 15) or type(patience) is not int or not 0 <= patience <= 12
            or type(mix) is not int or not 1 <= mix <= 99):
        raise ValueError("Check adjustment strength, early stopping and tag weight.")
    # Freeze learned corrections for comparable trials. Never record predictions as lessons.
    with postcheck.database() as db:
        offsets = postcheck.offsets(db)
        for t, in db.execute("SELECT tag FROM paused_tags"):
            offsets.pop(t, None)
    return dict(wanted=sorted(wanted), avoid=sorted(avoid), locked=sorted(locked),
                priority=sorted(priority), strength=strength, patience=patience, mix=mix,
                offsets={t: offsets[t] for t in targets if t in offsets})


def render_prompt(s, recipe):
    edits = recipe.get("edits", {})
    result = {}
    for field, group in (("positive", "wanted"), ("negative", "avoid")):
        original = s["base"][field]
        parts = original.split(",")
        remaining = set(s["adaptive"][group]) & edits.keys()
        for i, tag in prompt_tags(original):
            if tag in remaining:
                parts[i] = parts[i].replace(parts[i].strip(), f"({parts[i].strip()}:{edits[tag]/100:.2f})")
                remaining.remove(tag)
        text = ",".join(parts)
        for tag in sorted(remaining):
            text += (", " if text.strip() else "") + f"({tag}:{edits[tag]/100:.2f})"
        if len(text) > 8000:
            raise ValueError("Adjusted prompt exceeds 8000 characters.")
        result[field] = text
    return result


def tag_weight(a, tag):
    return 3 if tag in a["priority"] else 1


def evaluate(a, result, raw):
    import postcheck

    scores = {t: postcheck.shift(raw.get(t, 0), a["offsets"].get(t, 0))
              for t in a["wanted"] + a["avoid"]}
    total = sum(tag_weight(a, t) for t in scores)
    match = sum(tag_weight(a, t) * (v if t in a["wanted"] else 1 - v)
                for t, v in scores.items())
    ref = result["points"]
    agreement = round(100 * match / total, 2)
    result.update(confidence=scores, reference=ref, agreement=agreement,
                  points=round(ref + (agreement - ref) * a["mix"] / 100, 2))


def propose(s):
    a = s["adaptive"]
    edits = s["best"].get("edits", {})
    candidates = []
    for t in a["wanted"] + a["avoid"]:
        if t in a["locked"] or edits.get(t, 100) >= 150:
            continue
        values = [r["confidence"][t] for r in s["pending"]]
        # Both seeds must show the problem before changing either prompt.
        negative = t in a["avoid"]
        if (negative and min(values) < .35) or (not negative and max(values) >= .35):
            continue
        delta = a["strength"]
        new = dict(edits)
        new[t] = min(150, edits.get(t, 100) + delta)
        recipe = dict(s["best"], edits=new)
        attempts = sum(entry["candidate"] == recipe for entry in s["log"])
        severity = mean(values) if negative else 1 - mean(values)
        severity *= 1 + relevance(s, t, wanted=not negative)
        candidates.append((attempts, -tag_weight(a, t) * severity, t, recipe))
    if candidates:
        return min(candidates)[-1]


def plateau(s):
    n = s["adaptive"]["patience"]
    return n and len(s["log"]) >= n and all(
        r["decision"] != "Promoted candidate" for r in s["log"][-n:]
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
    if s.get("adaptive"):
        p.update(render_prompt(s, recipe))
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
            - (preference(s, c, ratings or {}) if s["influence"] else 0)
            - relevance(s, " ".join(s["lines"][i] for i in set(c["tags"]) - set(b["tags"]))),
            max([i for i, v in enumerate(tested) if v == c], default=-1),
        ),
    )


def decide(s, ratings):
    rows = s["pending"]
    a, b = rows[::2], rows[1::2]

    def points(row):
        rating = ratings.get(row["file"], 0)
        return (
            focused_points(s, row)
            + (rating or preference(s, row["recipe"], ratings) * 0.5) * s["influence"]
        )

    costs = [preservation_cost(s, x, y) for x, y in zip(a, b)]
    aa = round(mean(map(points, a)), 2)
    bb = round(mean(map(points, b)) - mean(costs), 2)
    ok = all(len(r["eyes"]) == 2 for r in b)
    reason = "Kept leader"
    if not ok:
        reason = "Missing eye detection"
    elif s["influence"] and any(ratings.get(r["file"]) == -1 for r in b):
        reason = "Passed in review"
    elif bb > aa + s["margin"] and all(
        points(y) - cost >= points(x) - s["margin"] for x, y, cost in zip(a, b, costs)
    ):
        s["best"] = s["next"]
        reason = "Promoted candidate"
    entry = dict(candidate=s["next"], leaderScore=aa, candidateScore=bb, decision=reason)
    if s.get("adaptive"):
        edits = s["next"]["edits"]
        before = a[0]["recipe"].get("edits", {})
        tag = next(t for t in edits if edits[t] != before.get(t))
        entry.update(tag=tag, negative=tag in s["adaptive"]["avoid"],
                     old=before.get(tag), weight=edits[tag], start=len(s["items"]) - 4)
    entry["preserve"] = s.pop("preserve", {})
    entry["keepCost"] = round(mean(costs), 2)
    entry["focus"] = s.pop("focus", {})
    s["log"].append(entry)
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
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=2)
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
                adaptive = s.get("adaptive")
                i = len(s["pending"])
                if s["next"] is None:
                    if not i:
                        with database() as db:
                            ratings = votes(db)
                            saved = reasons(db)
                            liked = reasons(db, keep=True)
                            revise(s, ratings)
                            s["focus"], s["preserve"], _ = review_memory(db, s, saved, liked, True)
                        if not adaptive:
                            s["next"] = choice(s, ratings)
                    if adaptive and i == 2:
                        s["next"] = propose(s)
                        if not s["next"]:
                            message = "No repeated, adjustable tag misses on both seeds"
                            s["pending"] = []
                            s["skip"] = s.get("skip", 0) + 2
                            break
                pair = i % 2 if adaptive else i // 2
                seed = (s["base"]["seed"] + s.get("skip", 0) + 2 * s["round"] + pair) % (2**53)
                challenger = i >= 2 if adaptive else i % 2
                recipe = s["next"] if challenger else s["best"]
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
                measured = detector.measure(data)
                result = grade(s["profile"], measured, s["weights"])
                result["features"] = {k: measured[k] for k in ("frame", "face", "eyes") if k in measured}
                if adaptive:
                    import tagger

                    with st.lock:
                        st.state["msg"] = "Checking generated tags"
                    with st.inference:
                        prediction = tagger.analyze_bytes(data, file=True)
                    evaluate(adaptive, result, prediction["raw"])
                r = dict(**item, **result, recipe=recipe)
                s["items"].append(r)
                s["pending"].append(r)
                with database() as db:
                    if len(s["pending"]) == 4:
                        if adaptive:
                            # Reuse the two baselines, then archive in matched seed order.
                            rows = s["pending"]
                            rows[1], rows[2] = rows[2], rows[1]
                            s["items"][-4:] = rows
                        decide(s, votes(db))
                        if adaptive and plateau(s):
                            message = "Early stop · no gains for %d batches" % adaptive["patience"]
                            break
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
    if a == "optPreview":
        settings = adaptive_settings(d["adaptive"], d["base"])
        return {k: settings[k] for k in ("wanted", "avoid", "locked", "priority")}
    if a == "optMeasure":
        if st.state["busy"]:
            raise ValueError("Wait for the active render.")
        with mutex:
            if not hasattr(action, "detector"):
                action.detector = vision.Detector()
            data = base64.b64decode(d["image"], validate=True)
            if d.get("quality"):
                measured = vision.inspect_art(action.detector, data, d.get("manual"))
                if d.get("styleFeatures"):
                    measured["styleFeatures"] = vision.style_features(data, measured, d.get("hair"))
                return measured
            return action.detector.measure(data)
    if a == "optState":
        with database() as db:
            names = list(db.execute("SELECT id,name FROM studies ORDER BY rowid DESC"))
            s = load(db, key or (names[0][0] if names else None)) if names else None
            if s and s["message"] == "Running" and running != s["id"]:
                s["message"] = "Interrupted · resume when ready"
            if s and s.get("adaptive"):
                s["leaderPrompt"] = render_prompt(s, s["best"])
            saved = reasons(db)
            liked = reasons(db, keep=True)
            focus, preserve, count = review_memory(db, s, saved, liked) if s else ({}, {}, 0)
            if s:
                s.pop("anchors", None)
            return dict(
                reasons={**saved, **liked},
                nextPreserve=list(preserve),
                nextFocus=focus,
                memoryCount=count,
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
        selected = d.get("reasons", [])
        allowed = set(REASONS)
        if v == 1:
            allowed.remove("Missing tags")
            allowed.add("Matched tags")
        if (not isinstance(selected, list) or len(selected) > len(REASONS)
                or any(not isinstance(x, str) or x not in allowed for x in selected)
                or (selected and not v)):
            raise ValueError("Select valid reasons for this vote.")
        with database() as db:
            unchanged = db.execute("SELECT v FROM votes WHERE file=?", (file,)).fetchone() == (v,)
            db.execute("DELETE FROM pass_reasons WHERE file=?", (file,))
            db.execute("DELETE FROM keep_reasons WHERE file=?", (file,))
            if selected:
                db.execute("INSERT INTO keep_reasons VALUES(?,?)" if v == 1 else
                           "INSERT INTO pass_reasons VALUES(?,?)",
                           (file, json.dumps(list(dict.fromkeys(selected)))))
            if unchanged:
                # Tapping a reason doesn't require rescoring the previous batch.
                return {}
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
            if s.get("project") and s["project"] != d.get("project"):
                raise ValueError("Open the original project to resume this experiment.")
        else:
            lines = list(
                dict.fromkeys(x.strip() for x in d["lines"].splitlines() if x.strip())
            )
            if d.get("adaptive"):
                lines = []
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
                project=d.get("project"),
                projectMemory=bool(d.get("project") and d.get("projectMemory")),
                base=d["base"],
                editorPrompt=d.get("editorPrompt"),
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
            if d.get("adaptive"):
                s["adaptive"] = adaptive_settings(d["adaptive"], s["base"])
                s["step"] = 0
            else:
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
    if s.get("adaptive") and s["log"][-1]["start"] != len(s["items"]) - 4:
        return
    s["pending"] = s["items"][-4:]
    s["best"] = s["pending"][0]["recipe"]
    previous = s["log"].pop()
    s["next"] = previous["candidate"]
    s["focus"] = previous.get("focus", {})
    s["preserve"] = previous.get("preserve", {})
    s["round"] -= 1
    decide(s, ratings)
