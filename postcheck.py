"""Public Danbooru post checks and per-tag score calibration."""

import re, json, math, sqlite3, hashlib, contextlib
from pathlib import Path
from urllib import request, parse, error
import tagger
import time, threading, base64
from functools import lru_cache

dbfile = Path.home() / ".local/share/illustration-studio-dev/wd-vit-v3.sqlite"


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


client = request.build_opener(request.ProxyHandler({}), NoRedirect())


def read(url, limit):
    try:
        with client.open(
            request.Request(
                url,
                headers={"User-Agent": "IllustrationStudio/1.0 (local tag comparison)"},
            ),
            timeout=25,
        ) as r:
            b = r.read(limit + 1)
    except error.HTTPError as e:
        raise ValueError(
            f"Danbooru returned HTTP {e.code}. Use a public post or retry later."
        ) from None
    except OSError:
        raise ValueError(
            "Could not reach Danbooru. Check the connection and retry."
        ) from None
    if len(b) > limit:
        raise ValueError("Response too large. Choose a smaller still image.")
    return b


def postid(url):
    u = parse.urlsplit(url.strip())
    hit = re.fullmatch(r"/posts/([1-9][0-9]{0,11})(?:\.json)?/?", u.path)
    if u.scheme != "https" or u.netloc.lower() != "danbooru.donmai.us" or not hit:
        raise ValueError("Paste a link like https://danbooru.donmai.us/posts/12345")
    return int(hit[1])


class SkipPost(ValueError):
    """A single unavailable post should not stop a batch."""


def media_url(url, sizes):
    if not isinstance(url, str):
        return False
    hit = re.fullmatch(
        r"https://cdn\.donmai\.us/(original|sample|180x180|360x360|720x720)/[a-f0-9]{2}/[a-f0-9]{2}/(?:sample-)?[a-f0-9]{32}\.(?:jpg|jpeg|webp|png)",
        url,
    )
    return bool(hit and hit[1] in sizes)


def load(pid):
    try:
        d = json.loads(read(f"https://danbooru.donmai.us/posts/{pid}.json", 2000000))
    except ValueError as exc:
        if "HTTP 404." in str(exc):
            raise SkipPost("Post not found.") from None
        raise
    if d.get("id") != pid or d.get("is_deleted") or d.get("is_banned"):
        raise SkipPost("Deleted or banned post.")
    tags = set(d.get("tag_string_general", "").split())
    if not tags:
        raise SkipPost("No general tags to compare.")
    original = d.get("file_url")
    sample = d.get("large_file_url")
    if not original and not sample and not d.get("preview_file_url"):
        raise SkipPost("Danbooru returned no public image link.")
    if d.get("file_ext") not in (None, "jpg", "jpeg", "png", "webp"):
        raise SkipPost("Unsupported media type. Still images only.")
    large = (
        d.get("image_width", 0) * d.get("image_height", 0) > 40000000
        or d.get("file_size", 0) > 25000000
    )
    candidates = []
    if not large and media_url(original, {"original"}):
        candidates.append(original)
    if media_url(sample, {"sample", "720x720"}) and sample != original:
        candidates.append(sample)
    for v in (d.get("media_asset") or {}).get("variants") or []:
        if (
            media_url(v.get("url"), {"720x720", "sample"})
            and v["url"] not in candidates
        ):
            candidates.append(v["url"])
    if not candidates:
        if large:
            raise SkipPost(
                "Original exceeds 40 MP or 25 MB and no public sample is available."
            )
        raise SkipPost("No supported public still image at analysis size.")
    for url in candidates:
        try:
            img = read(url, 25000000)
        except ValueError as exc:
            if "HTTP 404." in str(exc) or str(exc).startswith("Response too large"):
                continue
            raise
        if url == original and d.get("file_size") and len(img) != d["file_size"]:
            raise ValueError("Incomplete image download.")
        return img, tags
    raise SkipPost("Image unavailable or over the download limit.")


# Artist search and previews use fixed Danbooru endpoints. Only names returned by
# a recent artist search can be used for the separate preview request.
artist_lock = threading.Lock()
artist_next = 0
known_artists = {}


def artist_api(path, params):
    global artist_next
    with artist_lock:
        delay = artist_next - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        artist_next = time.monotonic() + 0.45
        try:
            return json.loads(
                read(
                    "https://danbooru.donmai.us/"
                    + path
                    + ".json?"
                    + parse.urlencode(params),
                    1000000,
                )
            )
        except ValueError as exc:
            if "HTTP 429." in str(exc):
                artist_next = time.monotonic() + 30
            raise


@lru_cache(maxsize=64)
def artist_rows(query, period):
    for pattern in (query + "*", "*" + query + "*"):
        data = artist_api(
            "tags",
            {
                "search[name_matches]": pattern,
                "search[category]": 1,
                "search[order]": "count",
                "limit": 12,
                "only": "name,category,post_count,is_deprecated,artist[id,is_banned,is_deleted]",
            },
        )
        results = []
        for item in data:
            name = item.get("name", "")
            artist = item.get("artist") or {}
            count = item.get("post_count", 0)
            if (
                item.get("category") != 1
                or item.get("is_deprecated")
                or artist.get("is_deleted")
                or artist.get("is_banned")
            ):
                continue
            if (
                type(count) != int
                or count <= 0
                or not re.fullmatch(r"[^\s*:]{1,160}", name)
                or query not in name.casefold()
            ):
                continue
            aid = artist.get("id")
            link = (
                f"https://danbooru.donmai.us/artists/{aid}"
                if type(aid) == int and aid > 0
                else "https://danbooru.donmai.us/posts?"
                + parse.urlencode({"tags": name})
            )
            results.append(dict(name=name, count=count, link=link))
        if results:
            return sorted(results, key=lambda r: (r["name"] != query, -r["count"]))[:6]
    return []


@lru_cache(maxsize=64)
def artist_thumb(name, period):
    rows = artist_api(
        "posts",
        dict(
            tags=name + " rating:g",
            limit=5,
            only="rating,is_deleted,is_banned,tag_string_artist,preview_file_url",
        ),
    )
    for row in rows:
        url = row.get("preview_file_url")
        if (
            row.get("rating") != "g"
            or row.get("is_deleted")
            or row.get("is_banned")
            or name not in row.get("tag_string_artist", "").split()
            or not media_url(url, {"180x180", "360x360"})
        ):
            continue
        image = read(url, 400000)
        if image.startswith(b"\xff\xd8\xff"):
            return base64.b64encode(image).decode("ascii")
    return ""


def artist_action(d):
    period = int(time.monotonic() // 600)
    if d["action"] == "artistPreview":
        name = d.get("name", "")
        if known_artists.get(name, 0) < time.monotonic():
            raise ValueError("Refresh the artist search.")
        return dict(jpeg=artist_thumb(name, period))
    query = "_".join(d["query"].strip().lower().split())
    if not re.fullmatch(r"[^*:\x00-\x1f]{2,80}", query):
        raise ValueError(
            "Type at least two letters of the artist tag without search operators."
        )
    results = artist_rows(query, period)
    for row in results:
        known_artists[row["name"]] = time.monotonic() + 600
    while len(known_artists) > 256:
        known_artists.pop(next(iter(known_artists)), None)
    return dict(artists=results)


@contextlib.contextmanager
def database():
    dbfile.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(dbfile, timeout=10)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS lessons(post INTEGER PRIMARY KEY, digest TEXT UNIQUE, votes TEXT)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS paused_tags(tag TEXT PRIMARY KEY, stamp INTEGER, wins INTEGER, losses INTEGER)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS lesson_total(id INTEGER PRIMARY KEY, n INTEGER)")
        if not db.execute("SELECT 1 FROM lesson_total").fetchone():
            db.execute("INSERT OR IGNORE INTO lesson_total SELECT 1,count(*) FROM lessons")
        db.execute(
            "CREATE TRIGGER IF NOT EXISTS tally_lessons AFTER INSERT ON lessons "
            "BEGIN UPDATE lesson_total SET n=n+1 WHERE id=1; END"
        )
        db.commit()  # Complete initial migration before callers start their transactions.
        yield db


def offsets(db, pid=0, digest=""):
    totals = {}
    for row in db.execute(
        "SELECT votes FROM lessons WHERE post!=? AND digest!=?", (pid, digest)
    ):
        for tag, v in json.loads(row[0]).items():
            s, n = totals.get(tag, (0, 0))
            totals[tag] = (s + v, n + 1)
    return {
        tag: max(-0.8, min(0.8, s / (4 + 0.20 * n))) for tag, (s, n) in totals.items()
    }


def shift(p, offset):
    return round(p / (p + (1 - p) * math.exp(-offset)), 4) if offset else p


def adjusted(db, raw, pid=0, digest=""):
    totals = offsets(db, pid, digest)
    for tag, in db.execute("SELECT tag FROM paused_tags"):
        totals.pop(tag, None)
    return {
        t: shift(p, totals.get(t, 0))
        for t, p in raw.items()
    }


def check(pid, digest, raw, tags, learn):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        before = db.execute("SELECT count(*) FROM lessons").fetchone()[0]
        prior = db.execute(
            "SELECT post FROM lessons WHERE post=? OR digest=?", (pid, digest)
        ).fetchone()
        duplicate = bool(prior)
        scores = adjusted(db, raw, pid, digest)
        saved = learn and not duplicate
        if saved:
            # Small regularized per-tag logit corrections. An absent label is weak evidence.
            votes = {
                t: round(1 - p if t in tags else -0.35 * p, 5) for t, p in raw.items()
            }
            db.execute(
                "INSERT INTO lessons VALUES(?,?,?)", (pid, digest, json.dumps(votes))
            )
        return dict(
            post=pid,
            lesson=prior[0] if prior else pid,
            raw=raw,
            scores=scores,
            truth=sorted(tags),
            learned=saved,
            duplicate=duplicate,
            count=before + int(saved),
        )


def run(d):
    pid = postid(d["url"])
    img, tags = load(pid)
    out = tagger.analyze_bytes(img, True)
    result = check(
        pid, hashlib.sha256(img).hexdigest(), out["raw"], tags, d.get("learn") is True
    )
    result["preview"] = out["preview"]
    return result


def forget(pid):
    with database() as db:
        db.execute("DELETE FROM lessons WHERE post=?", (pid,))
        return db.execute("SELECT count(*) FROM lessons").fetchone()[0]
