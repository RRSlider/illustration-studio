"""One durable, sequential tagger queue per Dev installation."""

import base64, csv, hashlib, json, re, threading, time
from collections import Counter
from functools import lru_cache
from urllib import parse
import gallery_sources as gallery
import hardware, postcheck, tagger

mutex = threading.RLock()
worker = None
stop = threading.Event()
message = ""
DB = postcheck.database


def init(db):
    postcheck.profile_tables(db)
    db.execute("CREATE TABLE IF NOT EXISTS artist_archives(archive INTEGER PRIMARY KEY, scan TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS gap_policy(id INTEGER PRIMARY KEY, enabled INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS gap_tests(digest TEXT PRIMARY KEY, labels TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS gap_media(tag TEXT PRIMARY KEY)")
    db.execute("CREATE TABLE IF NOT EXISTS gap_pages(tag TEXT PRIMARY KEY, page INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS scan_preference(id INTEGER PRIMARY KEY, mode TEXT)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS scan_archives(id INTEGER PRIMARY KEY, stamp INTEGER, mode TEXT, checked INTEGER, results TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS queue_state(id INTEGER PRIMARY KEY, data TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS queue_results(key TEXT PRIMARY KEY, digest TEXT UNIQUE, data TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS learning_runs(id INTEGER PRIMARY KEY, report TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS learning_samples(digest TEXT PRIMARY KEY, sample TEXT)"
    )
    # The pre-dashboard queue still has pooled scores, but no tag-level pairs.
    row = db.execute("SELECT data FROM queue_state WHERE id=1").fetchone()
    if row:
        state = json.loads(row[0])
        if "evaluation" not in state:
            metrics = state["metrics"]
            if "dan:adjusted" in metrics and (state["finished"] or state["cycles"]):
                record(db, dict(mode=state["mode"], stamp=None, legacy=True,
                                n=state["held"] if state["mode"] == "learn" else None,
                                original=metrics["dan:original"], adjusted=metrics["dan:adjusted"],
                                changes={}, events=[]))
            state["evaluation"] = {}
            db.execute("UPDATE queue_state SET data=? WHERE id=1", (json.dumps(state),))


def record(db, report):
    db.execute("INSERT INTO learning_runs(report) VALUES(?)", (json.dumps(report),))
    db.execute("DELETE FROM learning_runs WHERE id <= (SELECT max(id)-60 FROM learning_runs)")


def evaluate(state, raw, adjusted, truth):
    # Per-pass totals stay separate from the queue's cumulative watch counts.
    ev = state.setdefault("evaluation", {})
    ev["n"] = ev.get("n", 0) + 1
    guesses = []
    for name, scores in (("original", raw), ("adjusted", adjusted)):
        tags = {k for k, p in scores.items() if p >= 0.35}
        guesses.append(tags)
        totals = ev.setdefault(name, [0, 0, 0])
        totals[0] += len(tags & truth)
        totals[1] += len(tags)
        totals[2] += len(truth)
    changes = ev.setdefault("changes", {})
    for tag in guesses[0] ^ guesses[1]:
        correct = (tag in guesses[1]) == (tag in truth)
        changes.setdefault(tag, [0, 0])[0 if correct else 1] += 1


def review_tags(db, stamp):
    # Replay the final candidate (including paused tags) on the SAME unseen
    # examples. A changed decision earns one win or one loss per image.
    shifts = postcheck.offsets(db)
    paused = {t for t, in db.execute("SELECT tag FROM paused_tags")}
    changes = {}
    count = 0
    for sample, in db.execute(
        "SELECT sample FROM learning_samples WHERE digest NOT IN (SELECT digest FROM lessons)"
    ):
        count += 1
        for tag, (p, label) in json.loads(sample).items():
            guess = postcheck.shift(p, shifts.get(tag, 0)) >= 0.35
            if guess != (p >= 0.35):
                changes.setdefault(tag, [0, 0])[0 if guess == label else 1] += 1
    events = []
    for tag, (wins, losses) in changes.items():
        if count < 20 or wins + losses < 8:
            continue
        if tag not in paused and losses * 10 >= 9 * (wins + losses):
            db.execute("INSERT INTO paused_tags VALUES(?,?,?,?)", (tag, stamp, wins, losses))
            events.append([tag, "Paused", wins, losses])
        elif tag in paused and wins * 10 >= 9 * (wins + losses):
            db.execute("DELETE FROM paused_tags WHERE tag=?", (tag,))
            events.append([tag, "Restored", wins, losses])
    return events


def finish_evaluation(db, state):
    ev = state.pop("evaluation", {})
    state["evaluation"] = {}
    if ev:
        stamp = int(time.time())
        events = review_tags(db, stamp) if state["mode"] == "learn" else []
        record(db, dict(ev, stamp=stamp, mode=state["mode"], events=events))
    db.execute("DELETE FROM learning_samples")
    audit_gallery(db)


def dashboard():
    with DB() as db:
        db.execute("BEGIN IMMEDIATE")
        init(db)
        runs = []
        latest = {}
        events = []
        for report, in db.execute("SELECT report FROM learning_runs ORDER BY id DESC"):
            r = json.loads(report)
            changes = r.pop("changes")
            if not runs:
                latest = changes
            events.extend([[r["stamp"], *e] for e in r.pop("events")])
            runs.append(r)

        def ranked(sign):
            pairs = [(tag, w, l) for tag, (w, l) in latest.items() if sign * (w-l) > 0]
            return sorted(pairs, key=lambda row: (-abs(row[1] - row[2]), row[0]))[:5]

        return dict(
            autoGaps=automatic_enabled(db),
            visualFit={k:v for k,v in postcheck.visual_model(db).items() if k != "weights"},
            galleryLearning=postcheck.gallery_status(db),
            profiles=postcheck.profile_list(db),
            saved=db.execute("SELECT count(*) FROM lessons").fetchone()[0],
            lifetime=db.execute("SELECT n FROM lesson_total").fetchone()[0],
            paused=db.execute("SELECT tag,stamp,wins,losses FROM paused_tags ORDER BY stamp DESC,tag").fetchall(),
            runs=runs, better=ranked(1), worse=ranked(-1), events=events[:12],
        )


# Only search supported visual concepts, never project prompts or user images.
GAP_GROUPS = {
    "Lighting": " ".join(tagger.LIGHT),
    "Rendering": " ".join(tagger.RENDER),
    "Framing": " ".join(sorted(postcheck.LOOK_TAGS["Framing"])),
    "Style": " ".join(sorted(postcheck.STYLE_TAGS)),
    "Face and eyes": "eyelashes half-closed_eyes purple_eyes eyes_visible_through_hair smile blush",
}
GAP_TAGS = {t for text in GAP_GROUPS.values() for t in text.split()}


def gap_plan(db, config):
    group = config.get("group", "Lighting + rendering")
    size = config.get("size", 4)
    rounds = config.get("rounds", 1)
    if (type(size) is not int or size not in (2, 4, 8)
            or type(rounds) is not int or not 1 <= rounds <= 10):
        raise ValueError("Choose 2, 4 or 8 searches and 1–10 rounds.")
    if group == "Framing first":
        groups = ["Framing", "Style", "Lighting", "Rendering"]
    elif group == "Lighting + rendering":
        groups = ["Lighting", "Rendering"]
    elif group == "All categories":
        groups = list(GAP_GROUPS)
    elif group in GAP_GROUPS:
        groups = [group]
    else:
        raise ValueError("Choose a gap category.")
    try:
        known = GAP_TAGS & vocabulary()
    except FileNotFoundError:
        raise ValueError("Run Setup Tagger first.") from None
    positives = Counter()
    for data, in db.execute("SELECT votes FROM lessons"):
        # A positive vote means both a real label and a usable model score.
        positives.update(t for t, v in json.loads(data).items() if t in known and v >= 0)
    tested, missed = Counter(), Counter()
    for data, in db.execute(
        "SELECT labels FROM gap_tests WHERE digest NOT IN (SELECT digest FROM lessons)"
    ):
        for t, miss in json.loads(data).items():
            tested[t] += 1
            missed[t] += int(miss)
    paused = {t for t, in db.execute("SELECT tag FROM paused_tags")}
    pages = dict(db.execute("SELECT tag,page FROM gap_pages"))
    metrics = {tag: stats for group_data in postcheck.visual_model(db).get("groups", {}).values()
               for tag, stats in group_data.get("tagMetrics", {}).items()}
    buckets = []
    for category in groups:
        rows = []
        for tag in GAP_GROUPS[category].split():
            if tag not in known:
                continue
            n, total, errors = positives[tag], tested[tag], missed[tag]
            # Smooth small samples and rotate searches that produced no usable scores.
            risk = (errors + 1) / (total + 4)
            # Retry unsupported medium searches from earlier builds on their first page.
            retry = tag in ("watercolor_(medium)", "traditional_media") and not db.execute(
                "SELECT 1 FROM gap_media WHERE tag=?", (tag,)).fetchone()
            if retry:
                pages[tag] = 0
            score = (2 * retry + max(0, 1 - n / 20) + risk + .4 * (tag in paused)) / (1 + .25 * pages.get(tag, 0))
            if group == "Framing first":
                # Prioritize demonstrated misses and labels near the fitting
                # threshold, while still exploring previously unseen styles.
                quality = metrics.get(tag, {}).get("f1")
                weakness = (1-quality) if quality is not None else .4
                score = (2*risk + weakness + .6*(0 < n < 12) + .3*(n == 0)
                         + .5*(tag in paused)) / (1 + .35*pages.get(tag, 0))
            rows.append(dict(tag=tag, group=category, positives=n, tests=total,
                             misses=errors, paused=tag in paused, page=pages.get(tag, 0)+1,
                             priority=round(score, 4)))
        buckets.append(sorted(rows, key=lambda x: -x["priority"]))
    ranked = []
    if group == "Framing first":
        frame, style, light, render = buckets
        other = sorted(light + render, key=lambda row: -row["priority"])
        buckets = [frame, style, frame, other]
    while any(buckets):
        for bucket in buckets:
            if bucket:
                ranked.append(bucket.pop(0))
    if not ranked:
        raise ValueError("No matching general tags in this tagger vocabulary.")
    return dict(targets=ranked[:size], group=group, rounds=rounds, size=size)


def automatic_enabled(db):
    row = db.execute("SELECT enabled FROM gap_policy WHERE id=1").fetchone()
    return row is None or bool(row[0])


def automatic_followup(st):
    # Keep the same result table and duplicate checks. Only extend a completed
    # user learning pass once, never a test, watch, paused or manual gap run.
    global worker, message
    with mutex:
        if worker and worker.is_alive():
            return
        s = load()
        if (not s or not s["finished"] or s["mode"] != "learn" or s.get("gaps")
                or s.get("watch") or not s["learned"] or s.get("autoDone")
                or not all(src["site"] == "dan" for src in s["sources"])):
            return
        with DB() as db:
            if not automatic_enabled(db):
                return
            plan = gap_plan(db, dict(group="Framing first", size=4))
        s.update(autoDone=True, originalSources=s["sources"], originalPages=s["pages"],
                 originalCycles=s["cycles"], sources=gap_sources(plan), gaps=plan,
                 gapHistory=[], pages=1, cycles=0, finished=False, index=0, page=0, todo=[])
        save(s)
        stop.clear()
        message = "Finding more examples"
        worker = threading.Thread(target=run, args=(st, s, {}), daemon=True)
        worker.start()


def gap_sources(plan):
    return [dict(site="dan", tags=row["tag"]+" rating:g", target=row["tag"], start=row["page"])
            for row in plan["targets"]]


def gap_queue(db, config):
    plan = gap_plan(db, config)
    sources = gap_sources(plan)
    queue = create(dict(links="https://danbooru.donmai.us/posts?tags=" +
                       parse.quote(sources[0]["tags"]), pages=1, mode="learn"))
    queue.update(sources=sources, gaps=plan, gapHistory=[])
    return queue


def source(link):
    u = parse.urlsplit(link.strip())
    q = dict(parse.parse_qsl(u.query, max_num_fields=32))
    if u.scheme != "https" or any(
        k.lower() in ("api_key", "key", "user_id", "password", "token") for k in q
    ):
        raise ValueError("Paste a public HTTPS link without credentials.")

    def number(k, default):
        if not re.fullmatch("[0-9]{1,7}", q.get(k, default)):
            raise ValueError("Invalid starting page.")
        return int(q.get(k, default))

    if u.netloc == "danbooru.donmai.us":
        m = re.fullmatch(r"/artists/([1-9]\d{0,11})(?:\.json)?/?", u.path)
        if m:
            return dict(site="dan", artist=int(m[1]), start=1)
        if u.path in ("/posts", "/posts/", "/posts.json") and q.get("tags", "").strip():
            return dict(
                site="dan", tags=q["tags"].strip(), start=max(1, number("page", "1"))
            )
        return dict(site="dan", post=postcheck.postid(link), start=1)
    if (
        u.netloc in ("rule34.xxx", "www.rule34.xxx")
        and u.path == "/index.php"
        and q.get("page") == "post"
    ):
        if q.get("s") == "list" and q.get("tags", "").strip():
            return dict(
                site="r34", tags=q["tags"].strip(), start=1, offset=number("pid", "0")
            )
        if q.get("s") == "view" and number("id", "0") > 0:
            return dict(site="r34", post=int(q["id"]), start=1)
    if u.netloc == "e-hentai.org":
        _, gid, token = gallery.identify(link)
        return dict(
            site="eh",
            gid=gid,
            url=f"https://e-hentai.org/g/{gid}/{token}/",
            start=number("p", "0") + 1,
        )
    raise ValueError(
        "Use a Danbooru search, artist or post, Rule34.xxx list or post, or E-Hentai gallery."
    )


def create(d):
    pages, mode = d["pages"], d["mode"]
    links = list(dict.fromkeys(x.strip() for x in d["links"].splitlines() if x.strip()))
    name = look = ""
    if mode == "character":
        name = d.get("character", "").strip().lower().replace(" ", "_")
        look = d.get("look", "").strip() or "Default"
        if not re.fullmatch(r"[\w][\w.()'!+-]{0,149}", name) or len(look) > 60:
            raise ValueError("Enter one exact character tag and a look name up to 60 characters.")
        if not links:
            links = ["https://danbooru.donmai.us/posts?" + parse.urlencode(dict(tags=name + " solo"))]
    if not 1 <= len(links) <= 50 or any(len(x) > 2048 for x in links):
        raise ValueError("Use 1–50 public links, one per line.")
    if (
        type(pages) != int
        or not 1 <= pages <= 100
        or mode not in ("test", "learn", "study", "dataset", "character")
    ):
        raise ValueError("Choose a mode and 1–100 pages per link.")
    sources = [source(x) for x in links]
    for src in sources:
        if src["site"] == "eh" and d.get("allGallery", True) is True:
            src.update(start=1, allGallery=True)
        if src["site"] == "dan" and "post" not in src and d.get("allDanbooru") is True:
            src.update(start=1, allDanbooru=True)
    if mode == "character":
        for src in sources:
            if src["site"] != "dan" or "artist" in src:
                raise ValueError("Use a Danbooru character search or a public post.")
            if "tags" in src and name not in src["tags"].lower().split():
                raise ValueError("Include the exact character tag in each search, or leave Source links empty.")
    if mode == "learn" and any(x["site"] != "dan" for x in sources):
        raise ValueError(
            "Learning uses Danbooru only. Choose Artist study for other sources."
        )
    return dict(
        sources=sources,
        pages=pages,
        mode=mode,
        character=name, look=look,
        watch=d.get("watch") is True,
        index=0,
        page=0,
        todo=[],
        checked=0,
        skipped=0,
        duplicates=0,
        learned=0,
        held=0,
        scanned=0,
        cycles=0,
        due=0,
        finished=False,
        top={},
        issues=[],
        metrics={},
        evaluation={},
        recent=[],
    )


def credentials(s, d):
    if any(x["site"] == "r34" for x in s["sources"]):
        user, key = d.get("uid", "").strip(), d.get("secret", "").strip()
        if not re.fullmatch(r"[1-9]\d{0,14}", user) or not re.fullmatch(
            r"[!-~]{1,256}", key
        ):
            raise ValueError(
                "Enter your Rule34.xxx user ID and API key. They stay in memory for this run."
            )
        return dict(user_id=user, api_key=key)
    return {}


def r34(params, auth):
    try:
        rows = gallery.fetch(
            "https://api.rule34.xxx/index.php?"
            + parse.urlencode(
                dict(page="dapi", s="post", q="index", json=1, **params, **auth)
            )
        )
    except ValueError as exc:
        if "HTTP 429" in str(exc):
            raise ValueError("Rate limited. Wait before resuming.") from None
        raise ValueError(
            "Rule34.xxx unavailable. Check your API credentials or try later."
        ) from None
    if not isinstance(rows, list):
        raise ValueError("Rule34.xxx rejected the search. Check your key and tags.")
    return rows


def listing(src, n, auth):
    if "post" in src:
        return [src["post"]], True
    if src["site"] == "eh":
        page_info(src)
        if (n - 1) * 20 >= src["count"]:
            return [], True
        return gallery.scan_index(src["url"], n - 1)["numbers"], n * 20 >= src["count"]
    if src["site"] == "r34":
        # Web pid is a post offset. API pid is a zero-based page number.
        page, skip = divmod(src["offset"] + (n - 1) * 20, 20)
        rows = r34(dict(tags=src["tags"], limit=20, pid=page), auth)
        if skip and len(rows) == 20:
            rows += r34(dict(tags=src["tags"], limit=20, pid=page + 1), auth)
        rows = rows[skip : skip + 20]
    else:
        if "artist" in src and not src.get("tags"):
            src["tags"] = gallery.fetch(
                f"https://danbooru.donmai.us/artists/{src['artist']}.json?only=name"
            )["name"]
        tags, page = src["tags"], n
        if src.get("allDanbooru"):
            # Traverse decreasing IDs so new arrivals cannot shift numbered pages.
            # Keep the original query in the saved source and UI.
            tags = re.sub(r"(?i)(?<!\S)order:\S+", "", tags).strip()
            if not tags:
                raise ValueError("Add a Danbooru search tag in addition to the sort order.")
            page = "b" + str(src["before"]) if "before" in src else 1
        query = parse.urlencode(dict(tags=tags, page=page, limit=20, only="id"))
        rows = gallery.fetch("https://danbooru.donmai.us/posts.json?" + query)
    if not isinstance(rows, list):
        raise ValueError("Unexpected search response.")
    ids = [r["id"] for r in rows if isinstance(r, dict) and type(r.get("id")) is int and r["id"] > 0]
    if src.get("allDanbooru") and rows:
        if len(ids) != len(rows) or ids != sorted(ids, reverse=True):
            raise ValueError("Danbooru returned an invalid or unordered page. Resume to retry.")
        if "before" in src and ids[-1] >= src["before"]:
            raise ValueError("Danbooru repeated a page. Resume to retry from the saved position.")
        # Saved in the same queue snapshot as the pending IDs for this page.
        src["before"] = ids[-1]
    return ids, not rows


def retrieve(src, pid, auth):
    if src["site"] == "dan":
        if src.get("target"):
            return postcheck.load(pid, general_target=src["target"])
        return postcheck.load(pid)
    if src["site"] == "eh":
        data = gallery.public_page(src["url"], pid)
        return base64.b64decode(data["content"]), set()
    rows = r34(dict(id=pid, limit=1), auth)
    if not rows or int(rows[0]["id"]) != pid:
        raise ValueError("Post is unavailable.")
    item = rows[0]
    url = item.get("file_url", "")
    if not re.fullmatch(
        r"https://(?:[a-z0-9-]+\.)*rule34\.xxx/(?:images|samples)/[a-zA-Z0-9_/-]+\.(?:png|jpe?g|webp)",
        url,
    ):
        raise ValueError("Unsupported Rule34.xxx still image.")
    return gallery.fetch(url, image=True), set(item.get("tags", "").split())


@lru_cache(maxsize=1)
def vocabulary():
    with (tagger.root / "selected_tags.csv").open(encoding="utf8") as f:
        return {r["name"] for r in csv.DictReader(f) if r["category"] == "0"}


def process(s, src, pid, auth):
    site = src["site"]
    key = f"eh:{src['gid']}:{pid}" if site == "eh" else f"{site}:{pid}"
    with DB() as db:
        if db.execute("SELECT 1 FROM queue_results WHERE key=?", (key,)).fetchone() or (
            site == "dan"
            and s["mode"] in ("learn", "test")
            and db.execute("SELECT 1 FROM lessons WHERE post=?", (pid,)).fetchone()
        ):
            s["duplicates"] += 1
            return
        if s["mode"] == "character" and db.execute(
                "SELECT 1 FROM character_examples WHERE post=?", (pid,)).fetchone():
            s["duplicates"] += 1
            return
    character = s["mode"] == "character"
    if character:
        # A verified solo skin may also carry a user-selected appearance tag.
        if s["look"] in src.get("tags", "").split():
            data, labels, ext = postcheck.load(pid, s["character"], s["look"])
        else:
            data, labels, ext = postcheck.load(pid, s["character"])
    else:
        data, labels = retrieve(src, pid, auth)
    digest = hashlib.sha256(data).hexdigest()
    with DB() as db:
        duplicate = db.execute(
            "SELECT 1 FROM queue_results WHERE digest=?", (digest,)
        ).fetchone()
        if (duplicate and site != "eh") or (
            s["mode"] in ("learn", "test")
            and db.execute("SELECT 1 FROM lessons WHERE digest=?", (digest,)).fetchone()
        ):
            s["duplicates"] += 1
            return
        if character and db.execute(
                "SELECT 1 FROM character_examples WHERE digest=?", (digest,)).fetchone():
            s["duplicates"] += 1
            return
    prediction = (tagger.analyze_bytes(data, True, profile=True) if character
                  else tagger.analyze_bytes(data, True))
    raw = prediction["raw"]
    if site == "eh":
        evidence, raw = page_record(page_info(src), pid, digest, prediction)
        if duplicate:
            s["duplicates"] += 1
            return
    held = s["mode"] in ("learn", "character") and int(digest[:8], 16) % 5 == 0
    if site == "dan" and s["mode"] in ("test", "learn"):
        result = postcheck.check(
            pid, digest, raw, labels, s["mode"] == "learn" and not held,
            measurements=prediction.get("visualFeatures")
        )
        if result["duplicate"]:
            s["duplicates"] += 1
            return
        s["learned"] += int(result["learned"])
        s["held"] += int(held)
        adjusted = result["scores"]
        target = src.get("target")
        if target:
            stats = s.setdefault("gapResults", {}).setdefault(target, dict(
                checked=0, positives=0, held=0, misses=0))
            stats["checked"] += 1
            stats["positives"] += int(not held and target in raw and target in labels)
            stats["held"] += int(held)
            stats["misses"] += int(held and adjusted.get(target, 0) < .35)
    else:
        adjusted = raw
    if labels and not character and (s["mode"] == "test" or held):
        truth = labels & vocabulary()
        variants = [("original", raw)]
        if site == "dan":
            variants.append(("adjusted", adjusted))
            evaluate(s, raw, adjusted, truth)
        for name, scores in variants:
            predicted = {k for k, v in scores.items() if v >= 0.35}
            totals = s["metrics"].setdefault(site + ":" + name, [0, 0, 0])
            totals[0] += len(predicted & truth)
            totals[1] += len(predicted)
            totals[2] += len(truth)
    tags = sorted((k for k, v in raw.items() if v >= 0.35), key=raw.get, reverse=True)
    row = dict(
        source=key,
        link=len(s.get("originalSources", [])) + s["index"] + 1,
        tags=tags,
        caption=", ".join(tags),
        confidence={k: raw[k] for k in tags},
        held=held,
    )
    if site == "dan" and getattr(labels, "metadata", None):
        row["visualMeta"] = sorted(labels.metadata & tagger.VISUAL)
        row["otherMeta"] = sorted(labels.metadata - tagger.VISUAL)
    if site == "eh":
        row["galleryMatches"] = evidence
    if s.get("artistProject"):
        # Count each image at most once per tag, including verified media labels.
        row["fingerprint"] = digest
        if s.get("visualStudy"):
            import vision
            try:
                if not hasattr(process,"detector"):
                    process.detector = vision.Detector()
                row["measurements"] = vision.style_features(data,vision.inspect_art(process.detector,data))
            except (ValueError, OSError, ImportError) as exc:
                s["issues"] = ["Visual profile · "+str(exc)]+s["issues"][:4]
        visual = Counter(s.get("artistCounts", {}))
        visual.update((set(tags) | set(row.get("visualMeta", []))) & ARTIST_TAGS)
        s["artistCounts"] = dict(visual)
    with DB() as db:
        if site == "dan" and labels and (held or s["mode"] == "test") and not character:
            # Retain a bounded, independent replay set. Never use gallery labels as truth.
            checks = {t: (p, t in truth) for t, p in raw.items() if .05 <= p <= 1}
            db.execute("INSERT OR REPLACE INTO gallery_checks VALUES(?,?)", (digest, json.dumps(checks)))
            db.execute("DELETE FROM gallery_checks WHERE rowid IN "
                       "(SELECT rowid FROM gallery_checks ORDER BY rowid DESC LIMIT -1 OFFSET 500)")
        if character:
            caption = ", ".join(t for t in tags if t in labels) or "solo"
            row.update(character=s["character"], look=s["look"], caption=caption)
            db.execute(
                "INSERT INTO character_examples VALUES(?,?,?,?,?,?,?,?)",
                (pid, digest, s["character"], s["look"], int(held),
                 json.dumps(postcheck.descriptor(prediction["profile"])), caption, ext))
            s["held" if held else "learned"] += 1
            if (s["checked"]+1) % 20 == 0:
                postcheck.rebuild_profiles(db, s["character"])
        elif site == "dan" and held and labels:
            gaps = {t: adjusted.get(t, 0) < .35 for t in truth & GAP_TAGS}
            if gaps:
                db.execute("INSERT OR REPLACE INTO gap_tests VALUES(?,?)",
                           (digest, json.dumps(gaps)))
            # Include the lowest allowed visual threshold in the rollback audit.
            sample = {t: (p, t in truth) for t, p in raw.items() if .08 <= p <= .55}
            db.execute("INSERT INTO learning_samples VALUES(?,?)", (digest, json.dumps(sample)))
        db.execute(
            "INSERT INTO queue_results VALUES (?,?,?)", (key, digest, json.dumps(row))
        )
    s["checked"] += 1
    counts = Counter(s["top"])
    counts.update(tags)
    s["top"] = dict(counts)
    s["recent"] = [row] + s["recent"][:3]


ARTIST_TAGS = tagger.VISUAL | set((
    "colorful color_trace pixel_art retro_artstyle linear_hatching watercolor "
    "painting hatching_(texture) eyelashes long_eyelashes eye_reflection "
    "eyeshadow thick_eyelashes shaded_face rim_lighting volumetric_lighting"
).split())


def study_rows(rows):
    for row in rows:
        digest = row.get("fingerprint") or hashlib.sha256(row["source"].encode()).hexdigest()
        yield (digest, sorted((set(row["tags"])|set(row.get("visualMeta",[]))) & ARTIST_TAGS),
               row.get("measurements", {}))


def save(s, completed=False):
    with DB() as db:
        db.execute("BEGIN IMMEDIATE")
        if not s.get("gaps") and not s["checked"] and not s["scanned"]:
            db.execute("INSERT OR REPLACE INTO scan_preference VALUES(1,?)", (s["mode"],))
        if completed:
            if s.get("artistProject") and s["mode"] == "study":
                import projects
                projects.record_artist(s["artistProject"], s["artistScan"],
                                       s["checked"], s.get("artistCounts", {}),
                                       study_rows(json.loads(v) for v, in db.execute("SELECT data FROM queue_results")))
            if s["mode"] == "character":
                postcheck.rebuild_profiles(db, s["character"])
            finish_evaluation(db, s)
            if s.get("gaps"):
                for src in s["sources"]:
                    if src["target"] in tagger.VISUAL_META:
                        db.execute("INSERT OR IGNORE INTO gap_media VALUES(?)", (src["target"],))
                    db.execute("INSERT OR REPLACE INTO gap_pages VALUES(?,?)",
                               (src["target"], 0 if src.get("empty") else src["start"]))
                s["gapHistory"].append([src["target"] for src in s["sources"]])
                if s["cycles"] < s["gaps"]["rounds"]:
                    s["gaps"] = gap_plan(db, s["gaps"])
                    s["sources"] = gap_sources(s["gaps"])
                    s["finished"] = False
        db.execute("INSERT OR REPLACE INTO queue_state VALUES (1,?)", (json.dumps(s),))


def load():
    with DB() as db:
        db.execute("BEGIN IMMEDIATE")
        init(db)
        row = db.execute("SELECT data FROM queue_state WHERE id=1").fetchone()
        return json.loads(row[0]) if row else None


def step(s, auth):
    cycle = s["cycles"]
    src = s["sources"][s["index"]]
    if not s["todo"]:
        rows, end = listing(src, src["start"] + s["page"], auth)
        if src.get("target"):
            src["empty"] = not rows
        s["scanned"] += 1
        s["todo"] = rows
        s["end"] = end
    else:
        pid = s["todo"][0]
        try:
            process(s, src, pid, auth)
        except ValueError as exc:
            # Only skip known per-image failures. Pause for connectivity and setup errors.
            if not isinstance(exc, postcheck.SkipPost) and not str(exc).startswith(
                (
                    "Post is unavailable",
                    "A public original",
                    "No general tags",
                    "Choose an image",
                    "Unsupported Rule34",
                    "Unable to analyze this image",
                    "Online preview unavailable",
                    "No public preview",
                    "Response too large",
                    "Page is unavailable",
                )
            ):
                raise
            s["skipped"] += 1
            if isinstance(exc, postcheck.SkipPost):
                counts = s.setdefault("skipReasons", {})
                counts[str(exc)] = counts.get(str(exc), 0) + 1
            s["issues"] = [f"{pid} · {exc}"] + s["issues"][:4]
        s["todo"].pop(0)
    if not s["todo"]:
        s["page"] += 1
        if s["end"] or (not (src.get("allGallery") or src.get("allDanbooru")) and s["page"] >= s["pages"]):
            s["page"] = 0
            s["index"] += 1
        if s["index"] == len(s["sources"]):
            s["cycles"] += 1
            s["index"] = 0
            if s["watch"]:
                s["due"] = int(time.time()) + 21600
                for x in s["sources"]:
                    x.pop("before", None)
                    x.pop("count", None)
                    x.pop("labels", None)
            else:
                s["finished"] = True
    save(s, completed=s["cycles"] != cycle)


def run(st, s, auth):
    global message
    try:
        while not stop.is_set() and not s["finished"]:
            if s["due"] > time.time():
                message = "Watching · next scan in six hours or less"
                stop.wait(10)
                continue
            s["due"] = 0
            info, cfg, limits = hardware.current()
            wait = hardware.hold(info, cfg, limits)
            if not wait and hardware.priority == "galleries":
                with DB() as db:
                    page_schema(db)
                    if db.execute("SELECT 1 FROM page_jobs WHERE state='queued' LIMIT 1").fetchone():
                        wait = "Waiting for priority galleries"
            if wait or st.state["busy"] or not st.inference.acquire(False):
                message = wait or "Waiting for Studio"
                stop.wait(3)
                continue
            try:
                if st.state["busy"]:
                    continue
                message = "Scanning"
                step(s, auth)
            finally:
                st.inference.release()
            if not s["finished"]:
                stop.wait(1.5)
        message = "Complete" if s["finished"] else "Paused"
    except ValueError as exc:
        message = "Paused · " + str(exc)
    except Exception:
        message = "Paused · Unexpected response or storage error. Check the source and resume."
    finally:
        if hasattr(process,"detector"):
            del process.detector
        auth.clear()
        if s["mode"] == "character" and not s["finished"]:
            with DB() as db:
                postcheck.rebuild_profiles(db, s["character"])


def action(st, d):
    global worker, message
    with mutex:
        op = d["action"]
        active = bool(worker and worker.is_alive())
        s = load()
        if op == "gapPolicy":
            if type(d.get("enabled")) is not bool:
                raise ValueError("Choose automatic learning on or off.")
            with DB() as db:
                db.execute("INSERT OR REPLACE INTO gap_policy VALUES(1,?)", (int(d["enabled"]),))
            return dict(enabled=d["enabled"])
        if op == "gapPlan":
            with DB() as db:
                return gap_plan(db, d)
        if op == "characterForget":
            if active or (s and s.get("character") == d["name"]):
                raise ValueError("Finish and archive or clear the character scan first.")
            with DB() as db:
                db.execute("DELETE FROM character_examples WHERE name=?", (d["name"],))
                postcheck.rebuild_profiles(db, d["name"])
            return {}
        if op == "artistImport":
            if not getattr(st, "desktop_mode", False):
                raise ValueError("Open this project in Desktop Studio.")
            import projects
            with DB() as db:
                row = db.execute("""SELECT results, scan FROM scan_archives
                    LEFT JOIN artist_archives ON archive=id WHERE id=? AND mode='study'""",
                    (d["archive"],)).fetchone()
            if not row:
                raise ValueError("Choose an archived Artist study.")
            rows = json.loads(row[0])
            counts = Counter()
            for item in rows:
                counts.update((set(item["tags"]) | set(item.get("visualMeta", []))) & ARTIST_TAGS)
            scan = row[1] or hashlib.sha256(("archived-study-"+str(d["archive"])).encode()).hexdigest()[:32]
            projects.record_artist(d["project"], scan, len(rows), dict(counts), study_rows(rows))
            return {}
        if op == "batchArchives":
            with DB() as db:
                return dict(
                    lessons=db.execute("SELECT count(*) FROM lessons").fetchone()[0],
                    archives=[
                        dict(id=i, stamp=t, mode=m, count=c)
                        for i, t, m, c in db.execute(
                            "SELECT id,stamp,mode,checked FROM scan_archives ORDER BY id DESC"
                        )
                    ],
                )
        if op == "batchArchive":
            if active or not s or not s["finished"]:
                raise ValueError("Only a completed scan can be archived.")
            with DB() as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT data FROM queue_state WHERE id=1").fetchone()
                if not row or json.loads(row[0]) != s:
                    raise ValueError("Scan changed. Refresh before archiving.")
                results = (
                    "["
                    + ",".join(
                        r[0]
                        for r in db.execute(
                            "SELECT data FROM queue_results ORDER BY rowid"
                        )
                    )
                    + "]"
                )
                db.execute(
                    "INSERT INTO scan_archives(stamp,mode,checked,results) VALUES(?,?,?,?)",
                    (int(time.time()), s["mode"], s["checked"], results),
                )
                if s.get("artistScan"):
                    db.execute("INSERT INTO artist_archives VALUES(last_insert_rowid(),?)", (s["artistScan"],))
                if not s.get("gaps"):
                    db.execute("INSERT OR REPLACE INTO scan_preference VALUES(1,?)", (s["mode"],))
                preferred = db.execute("SELECT mode FROM scan_preference WHERE id=1").fetchone()
                db.execute("DELETE FROM queue_results")
                db.execute("DELETE FROM queue_state")
            message = ""
            return dict(preferred=preferred[0] if preferred else "test")
        if op == "batchExport":
            with DB() as db:
                if d.get("archive"):
                    row = db.execute(
                        "SELECT results FROM scan_archives WHERE id=?", (d["archive"],)
                    ).fetchone()
                    if not row:
                        raise ValueError("Archive not found.")
                    return json.loads(row[0])
                return [
                    json.loads(r[0])
                    for r in db.execute("SELECT data FROM queue_results ORDER BY rowid")
                ]
        if op == "batchPause":
            stop.set()
        if op in ("batchStart", "batchResume", "batchClear", "gapStart"):
            if active:
                raise ValueError("Pause the active queue first.")
            if op == "batchClear":
                with DB() as db:
                    if s and s["mode"] == "character":
                        postcheck.rebuild_profiles(db, s["character"])
                    db.execute("DELETE FROM learning_samples")
                    db.execute("DELETE FROM queue_results")
                    db.execute("DELETE FROM queue_state")
                message = ""
                return {}
            if op == "gapStart":
                if s:
                    raise ValueError("Finish and archive the existing scan before gap learning.")
                with DB() as db:
                    s = gap_queue(db, d)
            if op == "batchStart":
                if s:
                    raise ValueError("Export or clear the previous queue first.")
                s = create(d)
                if s["mode"] == "study" and d.get("project") and getattr(st,"desktop_mode",False):
                    import projects, uuid
                    s.update(artistProject=projects.key(d["project"]), artistScan=uuid.uuid4().hex, visualStudy=d.get("visualStudy") is True)
            if not s or s["finished"]:
                raise ValueError("Start a new queue.")
            auth = credentials(s, d)
            if not all((tagger.root / f).is_file() for f in tagger.files):
                raise ValueError("Run Setup Tagger before scanning online sources.")
            save(s)
            stop.clear()
            message = "Starting"
            worker = threading.Thread(target=run, args=(st, s, auth), daemon=True)
            worker.start()
            active = True
            s = load()
        if not s:
            with DB() as db:
                pref = db.execute("SELECT mode FROM scan_preference WHERE id=1").fetchone()
            return dict(preferred=pref[0]) if pref else {}
        if s["finished"]:
            message = "Complete"
        s.pop("evaluation", None)
        s["top"] = Counter(s["top"]).most_common(18)
        s["pending"] = len(s.pop("todo"))
        return dict(
            queue=s,
            active=active,
            message=(
                "Pausing after current item"
                if stop.is_set() and active
                else message or "Paused · Resume when ready"
            ),
        )


# E-Hentai metadata is a candidate list. Only independent image scores count.
ALIASES = {
    "blond_hair": "blonde_hair",
    "blonde": "blonde_hair",
    "swimsuits": "swimsuit",
    "swimwear": "swimsuit",
    "school_swimsuits": "school_swimsuit",
    "schoolgirl_uniform": "school_uniform",
    "school_uniforms": "school_uniform",
    "one_piece_swimsuit": "one-piece_swimsuit",
    "eyeglasses": "glasses",
    "thigh_highs": "thighhighs",
    "thigh_high_stockings": "thighhighs",
    "twintail": "twintails",
    "twin_tails": "twintails",
    "ponytails": "ponytail",
    "bunny_ears": "rabbit_ears",
    "animal_ear": "animal_ears",
    "kemonomimi": "animal_ears",
    # Gallery creature labels describe features, including costume ears.
    "cowgirl": "cow_girl",
    "bunny_girl": "rabbit_ears",
    "bunny_boy": "rabbit_ears",
    "additional_eyes": "extra_eyes",
    "chinese_dress": "china_dress",
    "gasmask": "gas_mask",
    "hair_buns": "hair_bun",
    "hairy_armpits": "armpit_hair",
    "school_gym_uniform": "gym_uniform",
    "schoolboy_uniform": "school_uniform",
    "tabi_socks": "tabi",
    "thigh_high_boots": "thigh_boots",
    "tracksuit": "track_suit",
    "catgirl": "cat_girl",
    "catboy": "cat_boy",
    "nekomimi": "cat_ears",
    "tan_lines": "tanlines",
    "sweating": "sweat",
    "big_breasts": "large_breasts",
    "big_ass": "large_ass",
    "long_gloves": "elbow_gloves",
    "high_heel": "high_heels",
    "blue_eye": "blue_eyes",
    "sailor_uniform": "serafuku",
    "hair_clips": "hairclip",
}
THUMBS = {}
page_lock = threading.Lock()
page_status = ""


def page_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS page_library(
        gid INTEGER,page INTEGER,link TEXT,title TEXT,digest TEXT,result TEXT,
        votes TEXT DEFAULT '{}', PRIMARY KEY(gid,page))""")
    db.execute("""CREATE TABLE IF NOT EXISTS page_jobs(
        gid INTEGER PRIMARY KEY, link TEXT, cursor INTEGER DEFAULT 1, total INTEGER DEFAULT 0,
        state TEXT DEFAULT 'queued', detail TEXT DEFAULT '', lease INTEGER DEFAULT 0,
        metadata TEXT DEFAULT '{}', skipped INTEGER DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS label_queue(
        gid INTEGER, page INTEGER, digest TEXT, state TEXT DEFAULT 'queued',
        lease REAL DEFAULT 0, detail TEXT DEFAULT '', PRIMARY KEY(gid,page))""")


def label_status(db):
    counts = dict(db.execute("SELECT state,count(*) FROM label_queue GROUP BY state"))
    row = db.execute("SELECT gid,page,detail FROM label_queue WHERE detail!='' ORDER BY rowid LIMIT 1").fetchone()
    return dict(total=sum(counts.values()), done=counts.get("done", 0),
                failed=counts.get("failed", 0), paused=bool(counts.get("paused")),
                running=bool(counts.get("queued")),
                detail=f"Gallery {row[0]} page {row[1]} · {row[2]}" if row else "")


def label_command(db, command):
    db.execute("BEGIN IMMEDIATE")
    if command == "start":
        if db.execute("SELECT 1 FROM label_queue WHERE lease>? OR state IN ('queued','paused') LIMIT 1",
                      (time.time(),)).fetchone():
            raise ValueError("A label update is already pending.")
        if not vocabulary() or not character_tags():
            raise ValueError("Set up the tagger before updating labels.")
        pending = []
        for gid, page, digest, data in db.execute("SELECT gid,page,digest,result FROM page_library ORDER BY gid,page"):
            if any(m.get("unscored") for m in reviewed(data, "{}")["matches"]):
                pending.append((gid,page,digest))
        db.execute("DELETE FROM label_queue")
        db.executemany("INSERT INTO label_queue(gid,page,digest) VALUES(?,?,?)", pending)
    elif command == "pause":
        db.execute("UPDATE label_queue SET state='paused' WHERE state='queued'")
    elif command == "resume":
        db.execute("UPDATE label_queue SET state='queued',detail='' WHERE state='paused'")
    else:
        raise ValueError("Unknown label update command.")
    return label_status(db)


def label_step():
    global page_status
    with DB() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM label_queue WHERE lease>? LIMIT 1", (time.time(),)).fetchone():
            return False
        row = db.execute("SELECT gid,page,digest FROM label_queue WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
        if not row:
            return False
        gid, page, digest = row
        lease = time.time() + 600
        db.execute("UPDATE label_queue SET lease=? WHERE gid=? AND page=?", (lease,gid,page))
    page_status = f"Scoring new labels · gallery {gid} · page {page}"
    state, detail = "done", ""
    try:
        score_new_labels(dict(gid=gid,page=page,digest=digest), learn=False)
    except Exception as exc:
        detail = str(exc)[:180] if isinstance(exc, ValueError) else "Update failed. Check tagger and storage."
        # Only page-specific problems should let the job move on.
        state = "failed" if detail.startswith(("The preview changed", "Page changed", "No public preview",
                    "Page is unavailable", "Online preview unavailable", "Unable to analyze this image")) else "paused"
    with DB() as db:
        if db.execute("UPDATE label_queue SET state=?,detail=?,lease=0 WHERE gid=? AND page=? AND lease=?",
                      (state,detail,gid,page,lease)).rowcount and state == "paused":
            db.execute("UPDATE label_queue SET state='paused' WHERE state='queued'")
    return True


def mapped_tag(label, known):
    ns, sep, value = label.partition(":")
    if sep and ns.lower() not in (
        "female",
        "male",
        "mixed",
        "other",
        "misc",
        "location",
    ):
        return None
    tag = re.sub(r"[ _]+", "_", gallery.fold(value if sep else label))
    normalized = tag.replace("-", "_")
    candidates = {tag, normalized, normalized.replace("_", "-")}
    for candidate in (tag, normalized):
        alias = ALIASES.get(candidate)
        if alias in known:
            return alias
    if tag in known:
        return tag
    hits = candidates & known
    return hits.pop() if len(hits) == 1 else None


@lru_cache(maxsize=1)
def character_tags():
    with (tagger.root / "selected_tags.csv").open(encoding="utf8") as f:
        return {r["name"] for r in csv.DictReader(f) if r["category"] == "4"}


def extra_label(label):
    ns, sep, value = gallery.fold(label).partition(":")
    name = (value if sep else ns).replace(" ", "_")
    if ns == "character":
        try:
            known = character_tags()
        except FileNotFoundError:
            known = set()
        # Accept an unambiguous two-part name in either order.
        names = {name}
        if name.count("_") == 1:
            names.add("_".join(reversed(name.split("_"))))
        hits = names & known
        if len(hits) == 1:
            return "character", hits.pop()
    elif (sep and ns not in {"female", "male", "mixed", "misc", "other", "location"}) or name in {
        "ai_generated", "ai_assisted", "translated"
    }:
        return "metadata", None
    return "manual", None


def add_labels(result, labels, raw=None, adjusted=None, characters=None):
    try:
        known = vocabulary()
    except FileNotFoundError:
        known = set(raw or {})
    for label in labels:
        tag = mapped_tag(label, known)
        kind = "visual"
        if not tag:
            kind, tag = extra_label(label)
            if kind == "metadata":
                result["unsupported"].append(label)
                continue
        scores = characters if kind == "character" else adjusted
        score = (scores or {}).get(tag)
        original = (raw or {}).get(tag) if kind == "visual" else score
        state = ("manual" if kind == "manual" else
                 "match" if score is not None and score >= .65 else
                 "review" if score is not None and score >= .35 else "weak")
        item = dict(label=label, tag=tag or "", score=score, raw=original, state=state)
        if kind != "visual":
            item["kind"] = kind
        if raw is None and tag:
            item["unscored"] = True
        result["matches"].append(item)
    result["matches"].sort(key=lambda x: x["score"] or 0, reverse=True)


def page_info(src):
    if "labels" not in src or "count" not in src:
        with gallery.guard:
            meta = gallery.lookup(src["url"])
        src.update(
            count=meta["count"],
            title=meta.get("title", str(src["gid"])),
            labels=list(dict.fromkeys(meta.get("tags", []))),
        )
    return src


def gallery_signal(db, gid, pid, digest, result, votes, mode):
    db.execute("DELETE FROM gallery_signals WHERE gid=? AND page=?", (gid, pid))
    if mode == "off":
        return
    by_tag = {}
    for m in result["matches"]:
        if m.get("kind") in ("manual", "character") or m.get("unscored"):
            continue
        decision = votes.get(m["label"])
        tag = m["tag"]
        if decision in ("yes", "no"):
            by_tag.setdefault(tag, set()).add(1 if decision == "yes" else -1)
        elif mode == "auto" and (m.get("raw") or 0) >= .95:
            # Only the unadjusted model can qualify a gallery label.
            by_tag.setdefault(tag, set()).add(0)
    for tag, values in by_tag.items():
        explicit = values - {0}
        if len(explicit) > 1:
            continue
        db.execute("INSERT INTO gallery_signals VALUES(?,?,?,?,?)",
                   (gid, pid, digest, tag, next(iter(explicit), 0)))


def audit_gallery(db, mode=None):
    if mode is None:
        mode = postcheck.gallery_status(db)["mode"]
        if mode == "off":
            return
    stats = {}
    # One image gets at most one vote per tag, even across mirror galleries.
    for tag, low, high in db.execute(
            "SELECT tag,min(vote),max(vote) FROM gallery_signals GROUP BY digest,tag"):
        if low < 0 < high:
            continue
        row = stats.setdefault(tag, [0, 0, 0])
        if low or high:
            row[0] += low or high
            row[1] += 1
        else:
            row[2] += 1
    report = dict(shifts={}, blocked={}, pending=[], reviewed=sum(r[1] for r in stats.values()),
                  automatic=sum(r[2] for r in stats.values()), checks=0)
    samples = {}
    if mode != "off":
        for encoded, in db.execute(
                "SELECT sample FROM gallery_checks WHERE digest NOT IN (SELECT digest FROM lessons) "
                "AND digest NOT IN (SELECT digest FROM gallery_signals)"):
            report["checks"] += 1
            for tag, pair in json.loads(encoded).items():
                if tag in stats:
                    samples.setdefault(tag, []).append(pair)
    base = postcheck.offsets(db) if stats else {}
    paused = {t for t, in db.execute("SELECT tag FROM paused_tags")}
    for tag, (net, manual, auto) in stats.items():
        pairs = samples.get(tag, [])
        eligible = auto >= 3 and report["checks"] >= 20 and len(pairs) >= 5
        if auto and not eligible:
            report["pending"].append(tag)
        # Cap the influence of correlated, unreviewed examples.
        weak = min(1.5, auto * .10) if eligible and (not manual or net > 0) else 0
        delta = .55 * (net + weak) / (4 + manual + weak)
        if not delta or tag in paused:
            continue
        wins = losses = 0
        error = 0
        for p, label in pairs:
            old = postcheck.shift(p, base.get(tag, 0))
            new = postcheck.shift(old, delta)
            error += (new-label)**2 - (old-label)**2
            if (old >= .35) != (new >= .35):
                if (new >= .35) == label:
                    wins += 1
                else:
                    losses += 1
        if losses > wins or (len(pairs) >= 5 and error > 0):
            report["blocked"][tag] = dict(wins=wins, losses=losses, samples=len(pairs))
        else:
            report["shifts"][tag] = delta
    db.execute("INSERT OR REPLACE INTO gallery_settings VALUES(1,?,?)", (mode, json.dumps(report)))


def refresh_signal(db, gid, pid):
    mode = postcheck.gallery_status(db)["mode"]
    if mode == "off":
        return
    digest, result, votes = db.execute(
        "SELECT digest,result,votes FROM page_library WHERE gid=? AND page=?", (gid,pid)).fetchone()
    def signals():
        return set(db.execute("SELECT digest,tag,vote FROM gallery_signals WHERE gid=? AND page=?", (gid, pid)))
    previous = signals()
    gallery_signal(db, gid, pid, digest, json.loads(result), json.loads(votes), mode)
    if signals() != previous:
        audit_gallery(db, mode)


def page_record(src, pid, digest, prediction):
    raw = prediction["raw"]
    key = (src["gid"], pid)
    with DB() as db:
        page_schema(db)
        db.execute("BEGIN IMMEDIATE")
        adjusted = postcheck.gallery_scores(db, postcheck.adjusted(db, raw, digest=digest))
        result = dict(matches=[], unsupported=[], labelVersion=2,
                      lessons=db.execute("SELECT count(*) FROM lessons").fetchone()[0])
        add_labels(result, src["labels"], raw, adjusted, prediction.get("characters"))
        db.execute(
            """INSERT INTO page_library(gid,page,link,title,digest,result)
            VALUES(?,?,?,?,?,?) ON CONFLICT(gid,page) DO UPDATE SET
            link=excluded.link,title=excluded.title,result=excluded.result,
            votes=CASE WHEN digest=excluded.digest THEN votes ELSE '{}' END,digest=excluded.digest""",
            (*key, src["url"], src["title"], digest, json.dumps(result)),
        )
        refresh_signal(db, *key)
    with page_lock:
        if prediction.get("preview"):
            THUMBS[key] = prediction["preview"]
            while len(THUMBS) > 48:
                THUMBS.pop(next(iter(THUMBS)))
    return result, adjusted


def enqueue_pages(db, link):
    src = source(link)
    if src["site"] != "eh":
        raise ValueError("Use an E-Hentai gallery link.")
    page_schema(db)
    db.execute(
        "INSERT OR IGNORE INTO page_jobs(gid,link) VALUES(?,?)",
        (src["gid"], src["url"]),
    )


def page_step(st):
    global page_status
    with DB() as db:
        page_schema(db)
        job = db.execute(
            """SELECT gid,link,cursor,metadata FROM page_jobs
            WHERE state='queued' AND lease<=? ORDER BY rowid LIMIT 1""",
            (time.time(),),
        ).fetchone()
        if not job and not db.execute("SELECT 1 FROM label_queue WHERE state='queued' LIMIT 1").fetchone():
            page_status = ""
            return False
    page_status = hardware.hold(*hardware.current())
    if (
        page_status
        or st.state["busy"]
        or (hardware.priority == "scans" and worker and worker.is_alive() and not message.startswith("Watching"))
        or not st.inference.acquire(False)
    ):
        page_status = page_status or "Waiting for Studio"
        return False
    try:
        if st.state["busy"]:
            return False
        if not job:
            return label_step()
        gid, link, pid, metadata = job
        lease = int(time.time()) + 300
        with DB() as db:
            if not db.execute(
                """UPDATE page_jobs SET lease=? WHERE gid=? AND state='queued'
                AND lease<=? AND cursor=?""",
                (lease, gid, time.time(), pid),
            ).rowcount:
                return False
        page_status = f"Gallery {gid} · page {pid}"
        src = json.loads(metadata) or source(link)
        skipped = 0
        detail = ""
        state = "queued"
        try:
            page_info(src)
            with DB() as db:
                exists = db.execute(
                    "SELECT 1 FROM page_library WHERE gid=? AND page=?", (gid, pid)
                ).fetchone()
            if not exists and pid <= src["count"]:
                gallery.scan_index(link, (pid - 1) // 20)
                data, _ = retrieve(src, pid, {})
                page_record(
                    src,
                    pid,
                    hashlib.sha256(data).hexdigest(),
                    tagger.analyze_bytes(data, True),
                )
            pid += 1
        except Exception as exc:
            detail = (
                str(exc)[:180]
                if isinstance(exc, ValueError)
                else "Preview or analysis failed. Retry to continue."
            )
            if isinstance(exc, gallery.PreviewConnectionError):
                state = "paused"
                detail = f"{detail} Resume at page {pid}."
            elif detail.startswith(
                (
                    "No public preview",
                    "Online preview unavailable",
                    "Page is unavailable",
                    "Unable to analyze this image",
                    "Response too large",
                )
            ):
                pid += 1
                skipped = 1
            else:
                state = "paused"
        if state == "queued" and pid > src.get("count", pid):
            state = "complete"
        with DB() as db:
            db.execute(
                """UPDATE page_jobs SET cursor=?,total=?,metadata=?,lease=0,
                state=CASE WHEN state='paused' AND ?!='complete' THEN state ELSE ? END,
                skipped=skipped+?,detail=? WHERE gid=? AND lease=?""",
                (
                    pid,
                    src.get("count", 0),
                    json.dumps(src),
                    state,
                    state,
                    skipped,
                    detail,
                    gid,
                    lease,
                ),
            )
        return True
    finally:
        st.inference.release()


def refresh_after_learning():
    if not postcheck.dbfile.exists():
        return
    state = load()
    if state and not state["finished"] and state.get("due", 0) <= time.time():
        return
    postcheck.refresh_visual()


def page_loop(st, halt):
    next_fit = 0
    while not halt.is_set():
        try:
            delay = 1.5 if page_step(st) else 6
            if time.monotonic() >= next_fit and not st.state["busy"]:
                next_fit = time.monotonic() + 30
                refresh_after_learning()
                automatic_followup(st)
        except Exception:
            delay = 15
        halt.wait(delay)


def reviewed(data, votes):
    result = json.loads(data)
    if not result.get("labelVersion"):
        labels = result["unsupported"]
        result["unsupported"] = []
        add_labels(result, labels)
    decisions = json.loads(votes)
    for item in result["matches"]:
        item["decision"] = decisions.get(item["label"], "auto")
    return result


def score_new_labels(d, *, learn=True):
    key = (d["gid"], d["page"])
    with DB() as db:
        row = db.execute("SELECT link,digest,result FROM page_library WHERE gid=? AND page=?", key).fetchone()
    if not row or row[1] != d["digest"]:
        raise ValueError("Page changed. Refresh the matches.")
    result = reviewed(row[2], "{}")
    labels = [m["label"] for m in result["matches"] if m.get("unscored")]
    if not labels:
        return True
    if not learn:
        # Reuse the gallery listing across consecutive saved pages.
        gallery.scan_index(row[0], (key[1] - 1) // 20)
    image = gallery.public_page(row[0], key[1])
    data = base64.b64decode(image["content"])
    if hashlib.sha256(data).hexdigest() != row[1]:
        raise ValueError("The preview changed. Existing scores and reviews were kept.")
    prediction = tagger.analyze_bytes(data, True)
    raw = prediction["raw"]
    with DB() as db:
        db.execute("BEGIN IMMEDIATE")
        adjusted = postcheck.gallery_scores(db, postcheck.adjusted(db, raw, digest=row[1]))
        result["matches"] = [m for m in result["matches"] if not m.get("unscored")]
        for item in result["matches"]:
            item.pop("decision", None)
        add_labels(result, labels, raw, adjusted, prediction.get("characters"))
        result["labelVersion"] = 2
        if not db.execute(
            "UPDATE page_library SET result=? WHERE gid=? AND page=? AND digest=? AND result=?",
            (json.dumps(result), *key, row[1], row[2]),
        ).rowcount:
            raise ValueError("Page changed. Refresh the matches.")
        if learn:
            refresh_signal(db, *key)
    return True


def review_queue(db, d, terms, cutoff, offset):
    """Rank saved evidence on demand. No queue state is written to the library."""
    gid = d.get("gid", 0)
    skipped = set(d.get("skip", []))
    counts = Counter()
    for data, votes in db.execute("SELECT result,votes FROM page_library WHERE votes!='{}'"):
        for m in reviewed(data, votes)["matches"]:
            if m["decision"] in ("yes", "no"):
                counts[m["tag"] or m["label"]] += 1
    ranked = []
    for g, n, title, digest, data, votes in db.execute(
        "SELECT gid,page,title,digest,result,votes FROM page_library WHERE ?=0 OR gid=?", (gid, gid)
    ):
        result = reviewed(data, votes)
        choices = []
        for m in result["matches"]:
            score = m["score"]
            if m["decision"] != "auto" or (score or 0) < cutoff:
                continue
            key = hashlib.sha256(json.dumps([g, n, digest, m["label"]]).encode()).hexdigest()[:24]
            if key in skipped:
                continue
            if d["filter"] == "spot":
                if score is None or score <= .90:
                    continue
                band = 3
            elif score is None or score < .05:
                band = 2
            elif score < .35:
                band = 1
            elif score < .65:
                band = 0
            elif score <= .90 and int(key[:8], 16) % 5 == 0:
                band = 3
            else:
                continue
            text = gallery.fold(m["label"] + " " + m["tag"]).replace("_", " ")
            if terms and not any(t in text for t in terms):
                continue
            previous = counts[m["tag"] or m["label"]]
            rank = (band, previous, abs((score or 0) - .5))
            m.update(reviewKey=key, priorReviews=previous,
                     priority=("Uncertain", "Low score", "Manual check", "Spot check")[band])
            choices.append((rank, text, m))
        if not choices or not all(any(t in text for _, text, _ in choices) for t in terms):
            continue
        choices.sort(key=lambda c: c[0])
        result["matches"] = [m for _, _, m in choices]
        entry = dict(gid=g, page=n, title=title, digest=digest, **result)
        ranked.append((choices[0][0], g, n, entry))
    ranked.sort(key=lambda item: item[:3])
    rows = [entry for _, _, _, entry in ranked]
    total = len(rows)
    remaining = sum(len(row["matches"]) for row in rows)
    if d["action"] == "pageList":
        rows = rows[offset:offset+1]
        with page_lock:
            for row in rows:
                row["preview"] = THUMBS.get((row["gid"], row["page"]))
    return dict(total=total, remaining=remaining, rows=rows)


def page_action(d):
    op = d["action"]
    gid, pid = d.get("gid", 0), d.get("page", 0)
    with DB() as db:
        page_schema(db)
        if op == "pageLabelQueue":
            return label_command(db, d.get("command"))
        if op == "pageLearning":
            mode = d.get("mode")
            if mode not in ("off", "review", "auto"):
                raise ValueError("Choose a gallery learning mode.")
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM gallery_signals")
            if mode != "off":
                for g, p, digest, result, votes in db.execute(
                        "SELECT gid,page,digest,result,votes FROM page_library"):
                    gallery_signal(db, g, p, digest, json.loads(result), json.loads(votes), mode)
            audit_gallery(db, mode)
            return postcheck.gallery_status(db)
        if op == "pageEnqueue":
            enqueue_pages(db, d["link"])
        if op == "pageJob":
            cmd = d.get("command")
            if cmd in ("paused", "queued"):
                db.execute(
                    "UPDATE page_jobs SET state=?,detail='' WHERE gid=? AND state!='complete'",
                    (cmd, gid),
                )
            elif cmd == "rescan":
                db.execute(
                    "UPDATE page_jobs SET cursor=1,metadata='{}',state='queued',skipped=0,detail='' WHERE gid=? AND lease<=?",
                    (gid, time.time()),
                )
            elif cmd == "remove":
                if db.execute(
                    "SELECT 1 FROM page_jobs WHERE gid=? AND lease>?",
                    (gid, time.time()),
                ).fetchone():
                    raise ValueError("Pause and wait for the current page to finish.")
                db.execute("DELETE FROM label_queue WHERE gid=?", (gid,))
                db.execute("DELETE FROM page_jobs WHERE gid=?", (gid,))
                db.execute("DELETE FROM page_library WHERE gid=?", (gid,))
                db.execute("DELETE FROM gallery_signals WHERE gid=?", (gid,))
                audit_gallery(db)
                with page_lock:
                    for k in list(THUMBS):
                        if k[0] == gid:
                            THUMBS.pop(k)
        if op == "pageVote":
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT result,votes,digest FROM page_library WHERE gid=? AND page=?",
                (gid, pid),
            ).fetchone()
            if (
                not row
                or row[2] != d.get("digest")
                or d.get("label")
                not in [m["label"] for m in reviewed(row[0], row[1])["matches"]]
            ):
                raise ValueError("Page changed. Refresh the matches.")
            votes = json.loads(row[1])
            if d["vote"] == "auto":
                votes.pop(d["label"], None)
            elif d["vote"] in ("yes", "no"):
                votes[d["label"]] = d["vote"]
            else:
                raise ValueError("Invalid review.")
            db.execute(
                "UPDATE page_library SET votes=? WHERE gid=? AND page=?",
                (json.dumps(votes), gid, pid),
            )
            refresh_signal(db, gid, pid)
            return True
        if op == "pagePreview":
            row = db.execute(
                "SELECT link,digest FROM page_library WHERE gid=? AND page=?",
                (gid, pid),
            ).fetchone()
            if not row:
                raise ValueError("Page no longer available.")
            data = gallery.public_page(row[0], pid)
            if hashlib.sha256(base64.b64decode(data["content"])).hexdigest() != row[1]:
                raise ValueError(
                    "Preview changed. Scan this page again before reviewing."
                )
            return data
        if op in ("pageList", "pageExport"):
            offset = max(0, int(d.get("offset", 0)))
            terms = [
                gallery.fold(t).replace("_", " ")
                for t in d.get("query", "").split(",")
                if t.strip()
            ]
            show = d.get("filter", "all")
            cutoff = 0 if show in ("manual", "metadata") else float(d.get("cut", 0)) / 100
            if show in ("priority", "spot"):
                return review_queue(db, d, terms, cutoff, offset)
            results = []
            count = 0
            for g, n, title, digest, data, votes in db.execute(
                """SELECT gid,page,title,digest,result,votes FROM page_library
                WHERE ?=0 OR gid=? ORDER BY gid DESC,page""",
                (gid, gid),
            ):
                r = reviewed(data, votes)

                def passes(m):
                    status = {"yes": "confirmed", "no": "rejected"}.get(
                        m["decision"], m["state"]
                    )
                    return (
                        show == "all"
                        or status == show
                        or (show == "positive" and status in ("match", "confirmed"))
                    ) and (not cutoff or (m["score"] or 0) >= cutoff)

                if show == "metadata":
                    if not r["unsupported"] or not all(
                        any(t in gallery.fold(label).replace("_", " ") for label in r["unsupported"])
                        for t in terms
                    ):
                        continue
                    terms_for_page = []
                else:
                    terms_for_page = terms
                candidates = [m for m in r["matches"] if passes(m)]
                if show != "metadata" and (show != "all" or cutoff) and not candidates:
                    continue
                if show == "all" and terms:
                    candidates = [
                        m
                        for m in candidates
                        if m["decision"] == "yes"
                        or (m["decision"] == "auto" and m["state"] == "match")
                    ]
                if not all(
                    any(
                        t in gallery.fold(m["label"] + " " + m["tag"]).replace("_", " ")
                        for m in candidates
                    )
                    for t in terms_for_page
                ):
                    continue
                count += 1
                if op == "pageList" and not offset < count <= offset + 8:
                    continue
                entry = dict(gid=g, page=n, title=title, digest=digest, **r)
                if op == "pageList":
                    with page_lock:
                        entry["preview"] = THUMBS.get((g, n))
                results.append(entry)
            return dict(total=count, rows=results)
        jobs = [
            dict(gid=g, state=s, done=min(c - 1, t), total=t, skipped=k, detail=e)
            for g, s, c, t, k, e in db.execute(
                "SELECT gid,state,cursor,total,skipped,detail FROM page_jobs ORDER BY gid DESC"
            )
        ]
        galleries = [
            dict(gid=g, title=t, count=n)
            for g, t, n in db.execute(
                "SELECT gid,max(title),count(*) FROM page_library GROUP BY gid ORDER BY gid DESC"
            )
        ]
        return dict(jobs=jobs, galleries=galleries, labels=label_status(db), status=page_status, learning=postcheck.gallery_status(db))
