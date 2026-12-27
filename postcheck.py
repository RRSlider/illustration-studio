"""Public Danbooru post checks and per-tag score calibration."""

import re, json, math, sqlite3, hashlib, contextlib
from pathlib import Path
from urllib import request, parse, error
import tagger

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


def load(pid):
    d = json.loads(read(f"https://danbooru.donmai.us/posts/{pid}.json", 2000000))
    if d.get("id") != pid or d.get("is_deleted") or d.get("is_banned"):
        raise ValueError("Post is unavailable.")
    url = d.get("file_url") or ""
    if not re.fullmatch(
        r"https://cdn\.donmai\.us/original/[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]{32}\.(jpg|jpeg|webp|png)",
        url,
    ):
        raise ValueError("A public original PNG, JPEG or WebP is required.")
    tags = set(d.get("tag_string_general", "").split())
    if not tags:
        raise ValueError("No general tags to compare.")
    if (
        d.get("image_width", 0) * d.get("image_height", 0) > 40000000
        or d.get("file_size", 0) > 25000000
    ):
        raise ValueError("Choose an image under 40 MP and 25 MB.")
    img = read(url, 25000000)
    if d.get("file_size") and len(img) != d["file_size"]:
        raise ValueError("Incomplete image download.")
    return img, tags


@contextlib.contextmanager
def database():
    dbfile.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(dbfile, timeout=10)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS lessons(post INTEGER PRIMARY KEY, digest TEXT UNIQUE, votes TEXT)"
        )
        yield db


def adjusted(db, raw, pid=0, digest=""):
    totals = {}
    for row in db.execute(
        "SELECT votes FROM lessons WHERE post!=? AND digest!=?", (pid, digest)
    ):
        for tag, v in json.loads(row[0]).items():
            s, n = totals.get(tag, (0, 0))
            totals[tag] = (s + v, n + 1)
    totals = {
        tag: max(-0.8, min(0.8, s / (4 + 0.20 * n))) for tag, (s, n) in totals.items()
    }
    return {
        t: round(p / (p + (1 - p) * math.exp(-totals.get(t, 0))), 4)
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
