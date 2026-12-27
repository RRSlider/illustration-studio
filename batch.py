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
    db.execute(
        "CREATE TABLE IF NOT EXISTS queue_state(id INTEGER PRIMARY KEY, data TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS queue_results(key TEXT PRIMARY KEY, digest TEXT UNIQUE, data TEXT)"
    )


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
    links = list(dict.fromkeys(x.strip() for x in d["links"].splitlines() if x.strip()))
    pages, mode = d["pages"], d["mode"]
    if not 1 <= len(links) <= 50 or any(len(x) > 2048 for x in links):
        raise ValueError("Use 1–50 public links, one per line.")
    if (
        type(pages) != int
        or not 1 <= pages <= 100
        or mode not in ("test", "learn", "study", "dataset")
    ):
        raise ValueError("Choose a mode and 1–100 pages per link.")
    sources = [source(x) for x in links]
    if mode == "learn" and any(x["site"] != "dan" for x in sources):
        raise ValueError(
            "Learning uses Danbooru only. Choose Artist study for other sources."
        )
    return dict(
        sources=sources,
        pages=pages,
        mode=mode,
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
        if "count" not in src:
            src["count"] = gallery.lookup(src["url"])["count"]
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
        query = parse.urlencode(dict(tags=src["tags"], page=n, limit=20, only="id"))
        rows = gallery.fetch("https://danbooru.donmai.us/posts.json?" + query)
    if not isinstance(rows, list):
        raise ValueError("Unexpected search response.")
    return [
        int(r["id"]) for r in rows if type(r.get("id")) is int and r["id"] > 0
    ], not rows


def retrieve(src, pid, auth):
    if src["site"] == "dan":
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
    data, labels = retrieve(src, pid, auth)
    digest = hashlib.sha256(data).hexdigest()
    with DB() as db:
        if db.execute(
            "SELECT 1 FROM queue_results WHERE digest=?", (digest,)
        ).fetchone() or (
            s["mode"] in ("learn", "test")
            and db.execute("SELECT 1 FROM lessons WHERE digest=?", (digest,)).fetchone()
        ):
            s["duplicates"] += 1
            return
    raw = tagger.analyze_bytes(data, True)["raw"]
    held = s["mode"] == "learn" and int(digest[:8], 16) % 5 == 0
    if site == "dan" and s["mode"] in ("test", "learn"):
        result = postcheck.check(
            pid, digest, raw, labels, s["mode"] == "learn" and not held
        )
        s["learned"] += int(result["learned"])
        s["held"] += int(held)
        adjusted = result["scores"]
    else:
        adjusted = raw
    if labels and (s["mode"] == "test" or held):
        truth = labels & vocabulary()
        variants = [("original", raw)]
        if site == "dan":
            variants.append(("adjusted", adjusted))
        for name, scores in variants:
            predicted = {k for k, v in scores.items() if v >= 0.35}
            totals = s["metrics"].setdefault(site + ":" + name, [0, 0, 0])
            totals[0] += len(predicted & truth)
            totals[1] += len(predicted)
            totals[2] += len(truth)
    tags = sorted((k for k, v in raw.items() if v >= 0.35), key=raw.get, reverse=True)
    row = dict(
        source=key,
        link=s["index"] + 1,
        tags=tags,
        caption=", ".join(tags),
        confidence={k: raw[k] for k in tags},
        held=held,
    )
    with DB() as db:
        db.execute(
            "INSERT INTO queue_results VALUES (?,?,?)", (key, digest, json.dumps(row))
        )
    s["checked"] += 1
    counts = Counter(s["top"])
    counts.update(tags)
    s["top"] = dict(counts)
    s["recent"] = [row] + s["recent"][:3]


def save(s):
    with DB() as db:
        db.execute("INSERT OR REPLACE INTO queue_state VALUES (1,?)", (json.dumps(s),))


def load():
    with DB() as db:
        init(db)
        row = db.execute("SELECT data FROM queue_state WHERE id=1").fetchone()
        return json.loads(row[0]) if row else None


def step(s, auth):
    src = s["sources"][s["index"]]
    if not s["todo"]:
        rows, end = listing(src, src["start"] + s["page"], auth)
        s["scanned"] += 1
        s["todo"] = rows
        s["end"] = end
    else:
        pid = s["todo"][0]
        try:
            process(s, src, pid, auth)
        except ValueError as exc:
            # Only skip known per-image failures. Pause for connectivity and setup errors.
            if not str(exc).startswith(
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
            s["issues"] = [f"{pid} · {exc}"] + s["issues"][:4]
        s["todo"].pop(0)
    if not s["todo"]:
        s["page"] += 1
        if s["end"] or s["page"] >= s["pages"]:
            s["page"] = 0
            s["index"] += 1
        if s["index"] == len(s["sources"]):
            s["cycles"] += 1
            s["index"] = 0
            if s["watch"]:
                s["due"] = int(time.time()) + 21600
                for x in s["sources"]:
                    x.pop("count", None)
            else:
                s["finished"] = True
    save(s)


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
        auth.clear()


def action(st, d):
    global worker, message
    with mutex:
        op = d["action"]
        active = bool(worker and worker.is_alive())
        s = load()
        if op == "batchExport":
            with DB() as db:
                return [
                    json.loads(r[0])
                    for r in db.execute("SELECT data FROM queue_results ORDER BY rowid")
                ]
        if op == "batchPause":
            stop.set()
        if op in ("batchStart", "batchResume", "batchClear"):
            if active:
                raise ValueError("Pause the active queue first.")
            if op == "batchClear":
                with DB() as db:
                    db.execute("DELETE FROM queue_results")
                    db.execute("DELETE FROM queue_state")
                message = ""
                return {}
            if op == "batchStart":
                if s:
                    raise ValueError("Export or clear the previous queue first.")
                s = create(d)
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
            return {}
        if s["finished"]:
            message = "Complete"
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
