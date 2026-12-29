"""Public Danbooru post checks and per-tag score calibration."""

import re, json, math, sqlite3, hashlib, contextlib
from pathlib import Path
from urllib import request, parse, error
import tagger
import time, threading, base64, secrets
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


class PostLabels(set):
    """Keep metadata available for inspection without treating file facts as pixels."""
    def __init__(self, post):
        self.metadata = set((post.get("tag_string_meta") or "").split())
        super().__init__((post.get("tag_string_general") or "").split())
        self.update(tagger.VISUAL & self.metadata)


def load(pid, character=None, appearance=None, *, general_target=None):
    try:
        d = json.loads(read(f"https://danbooru.donmai.us/posts/{pid}.json", 2000000))
    except ValueError as exc:
        if "HTTP 404." in str(exc):
            raise SkipPost("Post not found.") from None
        raise
    if d.get("id") != pid or d.get("is_deleted") or d.get("is_banned"):
        raise SkipPost("Deleted or banned post.")
    tags = PostLabels(d)
    if general_target and (d.get("rating") != "g" or general_target not in tags):
        raise SkipPost("Rating or target tag changed.")
    if not tags:
        raise SkipPost("No general tags to compare.")
    if character:
        names = set(d.get("tag_string_character", "").split())
        if character not in names:
            raise SkipPost("Requested character tag absent.")
        if "solo" not in tags or names - {character, appearance}:
            raise SkipPost("Use solo posts with only the selected character and optional appearance tag.")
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
        if character:
            return img, tags, url.rsplit(".", 1)[-1]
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
        db.execute(
            "CREATE TABLE IF NOT EXISTS upload_feedback("
            "digest TEXT, tag TEXT, vote INTEGER CHECK(vote IN (-1,1)), PRIMARY KEY(digest,tag))"
        )
        db.execute("CREATE TABLE IF NOT EXISTS visual_examples(digest TEXT PRIMARY KEY, features TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS gallery_settings(id INTEGER PRIMARY KEY, mode TEXT, report TEXT)")
        db.execute("""CREATE TABLE IF NOT EXISTS gallery_signals(
            gid INTEGER, page INTEGER, digest TEXT, tag TEXT, vote INTEGER, PRIMARY KEY(gid,page,tag))""")
        db.execute("CREATE TABLE IF NOT EXISTS gallery_checks(digest TEXT PRIMARY KEY, sample TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS dan_looks(digest TEXT PRIMARY KEY, data TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS visual_fit(id INTEGER PRIMARY KEY, data TEXT)")
        db.execute("CREATE TRIGGER IF NOT EXISTS invalidate_visual AFTER DELETE ON lessons "
                   "BEGIN DELETE FROM visual_fit; END")
        db.execute("CREATE TABLE IF NOT EXISTS quick_session(id INTEGER PRIMARY KEY,data TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS quick_votes(digest TEXT,tag TEXT,vote INTEGER CHECK(vote IN(-1,0,1)),session TEXT,PRIMARY KEY(digest,tag))")
        db.commit()  # Complete initial migration before callers start their transactions.
        yield db


def offsets(db, pid=0, digest=""):
    rows = db.execute("SELECT votes FROM lessons WHERE post!=? AND digest!=?", (pid, digest))
    return lesson_offsets(json.loads(row[0]) for row in rows)


def lesson_offsets(lessons):
    totals = {}
    evidence = {}
    for votes in lessons:
        for tag, v in votes.items():
            if tag in tagger.VISUAL:
                # Reconstruct the model score from the stored signed lesson.
                p = 1 - v if v >= 0 else -v / .35
                if .08 <= round(p, 4) < .35:
                    evidence.setdefault(tag, []).append((round(p, 4), v >= 0))
            s, n = totals.get(tag, (0, 0))
            totals[tag] = (s + v, n + 1)
    shifts = {
        tag: max(-.8, min(.8, s / (4 + .20 * n))) for tag, (s, n) in totals.items()
    }
    # Only relax a visual cutoff if the newly admitted band itself is reliable.
    # The outer threshold remains .35 and rollback still sees the entire change.
    for tag, rows in evidence.items():
        initial = shifts.get(tag, 0)
        if initial <= 0:
            continue
        for floor in (.08, .10, .125, .15, .175):
            band = [label for p, label in rows if p >= floor and shift(p, initial) < .35]
            if sum(band) >= 4 and sum(band) >= .65 * len(band):
                shifts[tag] = max(initial, math.log(.35 * (1 - floor) / (.65 * floor)))
                break
    return shifts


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


# Only accept reviews of actual full-image predictions from this session.
# Keep the image bytes out of the feedback database.
_uploads = {}
_upload_lock = threading.Lock()


def gallery_status(db):
    row = db.execute("SELECT mode,report FROM gallery_settings WHERE id=1").fetchone()
    if not row:
        return dict(mode="off", shifts={}, blocked={}, pending=[], reviewed=0, automatic=0, checks=0)
    return dict(mode=row[0], **json.loads(row[1]))


def gallery_scores(db, scores):
    for tag, offset in gallery_status(db)["shifts"].items():
        if tag in scores:
            scores[tag] = shift(scores[tag], offset)
    return scores


def visual_key(data, raw):
    # Sample a coarse color histogram and spatial color grid from the same
    # padded preview the model received. Never persist the pixels themselves.
    colors, grid = {}, {}
    if len(data) == 448 * 448 * 4:
        for y in range(4, 448, 8):
            for x in range(4, 448, 8):
                i = (y * 448 + x) * 4
                r, g, b = data[i:i+3]
                if min(r,g,b) > 248:
                    continue
                key = str((r//64)*16 + (g//64)*4 + b//64)
                colors[key] = colors.get(key, 0) + 1
                cell = f"{y//112}-{x//112}-{key}"
                grid[cell] = grid.get(cell, 0) + 1
    return descriptor(dict(tags=raw, color=colors, detail=grid))


def memory_suggestions(db, digest, features, raw, votes):
    best = {}
    for other, encoded in db.execute("SELECT digest,features FROM visual_examples WHERE digest!=?", (digest,)):
        score = similarity(features, json.loads(encoded))
        if score >= .55:
            best[other] = score
    hits = {}
    for other, tag, vote in db.execute("SELECT digest,tag,vote FROM upload_feedback"):
        if other not in best or tag in votes or raw.get(tag, 0) >= .35:
            continue
        row = hits.setdefault(tag, [0, 0, 0])
        i = 0 if vote > 0 else 1
        row[i] = max(row[i], best[other])
        row[2] += int(vote > 0)
    result = [dict(tag=t, similarity=p, examples=n) for t,(p,q,n) in hits.items()
              if p >= .62 and p > q + .04]
    return sorted(result, key=lambda r: -r["similarity"])[:8]


# Only source-listed visual labels can be suggested. Context helps match a
# composition but is never copied into the draft as a subject or identity.
STYLE_TAGS = set("monochrome greyscale sepia colorful realistic retro_artstyle pixel_art "
                 "limited_palette pastel_colors traditional_media faux_traditional_media mixed_media".split())
STYLE_TAGS.update("chibi comic spot_color chromatic_aberration abstract surreal photorealistic "
                  "multiple_monochrome 1970s_(style) 1980s_(style) 1990s_(style) 2000s_(style) "
                  "western_comics_(style)".split())
LOOK_TAGS = {
    "Framing": set(("portrait close-up extreme_close-up upper_body lower_body full_body cowboy_shot "
                    "wide_shot very_wide_shot from_above from_below from_side from_behind profile "
                    "dutch_angle foreshortening looking_back depth_of_field perspective pov "
                    "over_the_shoulder cropped multiple_views fisheye").split()),
    "Lighting": set(tagger.LIGHT) | set("sunrise dawn shade tree_shade glow reflection dark dim_lighting".split()),
    "Rendering": STYLE_TAGS | tagger.VISUAL_META | set("colorful realistic retro_artstyle pixel_art flat_color color_trace "
                                        "limited_palette pastel_colors thick_lineart".split()),
}
LOOK_CONTEXT = {
    "Framing": set("face_focus feet_out_of_frame head_out_of_frame solo standing sitting looking_at_viewer".split()),
    "Lighting": set("sun moon full_moon candle flame neon sky night_sky window day outdoors indoors".split()),
    "Rendering": set("white_background simple_background transparent_background gradient_background "
                     "flat_color silhouette sketch outline shading".split()),
}
LOOK_PIXELS = {"Framing": (), "Lighting": ("dark","rim","warmth","contrast"),
               "Rendering": ("edges","color","contrast")}
LOOK_KEYS = set.union(*LOOK_TAGS.values(), *LOOK_CONTEXT.values())


def look_similarity(group, query, sample, pixels, other):
    # Magnitude-sensitive overlap avoids treating a 5% score like a 95% score.
    direct = LOOK_TAGS[group]
    keys = direct | LOOK_CONTEXT[group]
    shared = sum(min(query[t],sample[t]) * (1 if t in direct else .25)
                 for t in query.keys() & sample.keys() & keys)
    total = sum(max(query.get(t,0),sample.get(t,0)) * (1 if t in direct else .25)
                for t in (query.keys() | sample.keys()) & keys)
    overlap = shared / total if total else 0
    dims = LOOK_PIXELS[group]
    if dims and all(k in pixels and k in other for k in dims):
        scales = dict(dark=.23, rim=.18, warmth=.18, contrast=.09, edges=.07, color=.14)
        distance = sum(((pixels[k]-other[k])/scales[k])**2 for k in dims)/len(dims)
        measured = 1/(1+distance)
        if not query.keys() & direct:
            return .8*measured
        return .6*overlap+.4*measured
    # Shared context alone (e.g. two indoor scenes) is weak evidence.
    return overlap if query.keys() & sample.keys() & direct else .45*overlap


def danbooru_looks(db, raw, pixels=None, exclude=""):
    import heapq
    query = {t:p for t,p in raw.items() if t in LOOK_KEYS}
    paused = {t for t, in db.execute("SELECT tag FROM paused_tags")}
    nearest = {k:[] for k in LOOK_TAGS}
    pixels = pixels or {}
    count = 0
    for post, encoded, info in db.execute(
        """SELECT l.post,l.votes,e.data FROM lessons l LEFT JOIN dan_looks e
           ON e.digest=l.digest WHERE l.digest!=? AND l.post>0""", (exclude,)):
        # Signed lesson votes encode both original scores and positive tag matches.
        votes = {t:v for t,v in json.loads(encoded).items() if t in LOOK_KEYS}
        sample = {t:round(1-v if v>=0 else -v/.35,4) for t,v in votes.items()}
        extra = json.loads(info) if info else {}
        labels = {t for t,v in votes.items() if v>=0} | set(extra.get("tags", []))
        labels -= paused
        if not any(labels & tags for tags in LOOK_TAGS.values()):
            continue
        count += 1
        for group, tags in LOOK_TAGS.items():
            confirmed = labels & tags
            if group == "Rendering" and pixels.get("color", 0) > .12:
                confirmed -= {"greyscale", "monochrome", "sepia"}
            if not confirmed:
                continue
            score = look_similarity(group, query, sample, pixels, extra.get("pixels",{}))
            if score < .42:
                continue
            heap = nearest[group]
            entry = (score,post,confirmed)
            if len(heap)<7:
                heapq.heappush(heap,entry)
            elif entry[:2]>heap[0][:2]:
                heapq.heapreplace(heap,entry)
    groups = {}
    for group, entries in nearest.items():
        support = {}
        for score,post,labels in sorted(entries,reverse=True):
            for t in sorted(labels):
                support.setdefault(t,[]).append((post,score))
        options = []
        for tag, hits in support.items():
            similarity = round(sum(s for _,s in hits)/len(hits),3)
            options.append(dict(tag=tag,posts=[p for p,_ in hits],similarity=similarity,
                                suggest=len(hits)>=3 and len(hits)/len(entries)>=.6 and similarity>=.65))
        options.sort(key=lambda x:(-len(x["posts"]),-x["similarity"],x["tag"]))
        groups[group] = dict(neighbors=len(entries),options=options[:3])
    return dict(examples=count,groups=groups)


# Local second-stage classifiers. No image data, upload feedback or batch test
# rows enter training. Unlisted Danbooru tags can be missing annotations.
FIT_GROUPS = {**LOOK_TAGS, "Style": STYLE_TAGS, "Rendering": LOOK_TAGS["Rendering"] - STYLE_TAGS}
FIT_VERSION = 2


def visual_model(db):
    row = db.execute("SELECT data FROM visual_fit WHERE id=?", (FIT_VERSION,)).fetchone()
    model = json.loads(row[0]) if row else {}
    return model if model.get("version") == FIT_VERSION else {}


def visual_features(group, raw, tag):
    keys = LOOK_KEYS if group in ("Rendering", "Style") else LOOK_TAGS[group] | LOOK_CONTEXT[group]
    p = min(.9999, max(.0001, raw[tag]))
    return {"bias": 1., "strength": math.log(p / (1-p)),
            **{t: raw[t] for t in raw if t != tag and t in keys and raw[t] >= .05}}


def visual_predict(weights, features, p):
    delta = sum(v * weights.get(k, 0.) for k, v in features.items())
    return shift(p, max(-2., min(2., delta)))


def fit_tag(rows):
    # L2-regularized logistic regression with the raw logit as a fixed
    # starting point. Diagonal curvature bound gives a stable gradient step.
    if len(rows) < 16 or min(sum(y for _, y, _ in rows), sum(not y for _, y, _ in rows)) < 4:
        return {}
    weights = {}
    step = 1 / (3 + .25 * sum(v*v for _, _, x in rows for v in x.values()))
    for _ in range(32):
        gradient = {k: -3*w for k,w in weights.items()}
        for _, y, x in rows:
            z = x["strength"] + sum(v*weights.get(k, 0.) for k,v in x.items())
            err = y - 1 / (1 + math.exp(-max(-30., min(30., z))))
            for k,v in x.items():
                gradient[k] = gradient.get(k, 0.) + err*v
        for k,v in gradient.items():
            weights[k] = weights.get(k, 0.) + step*v
    return weights


def visual_metrics(pairs):
    hits = sum(y and p >= .35 for y,p in pairs)
    total = sum(y + (p >= .35) for y,p in pairs)
    return dict(f1=2*hits/max(1,total), error=sum((y-p)**2 for y,p in pairs)/max(1,len(pairs)))


def train_visual(lessons):
    # Keep all candidates from one image together. Use a different hash
    # from the queue's reserved test split. Refit both scorers in each fold.
    samples = {g: {} for g in FIT_GROUPS}
    folds = []
    for digest, encoded in lessons:
        fold = hashlib.sha256(digest.encode()).digest()[0] % 5
        votes = {t:v for t,v in json.loads(encoded).items() if t in LOOK_KEYS}
        folds.append((fold, votes))
        raw = {t:round(1-v if v >= 0 else -v/.35, 4) for t,v in votes.items()}
        for group, tags in FIT_GROUPS.items():
            for tag in tags.intersection(raw):
                if raw[tag] >= .05:
                    x = visual_features(group, raw, tag)
                    samples[group].setdefault(tag, []).append((fold, raw[tag], votes[tag]>=0, x))
    baselines = [lesson_offsets(v for f,v in folds if f != i) for i in range(5)]
    model = dict(version=FIT_VERSION, count=len(folds), groups={}, weights={})
    for group, tags in samples.items():
        before, after, weights = [], [], {}
        diagnostics = {}
        for tag, rows in sorted(tags.items()):
            tested = len(after)
            for i, baseline in enumerate(baselines):
                fit = fit_tag([(p,y,x) for f,p,y,x in rows if f != i])
                if not fit:
                    continue
                for f,p,y,x in rows:
                    if f == i:
                        before.append((y, shift(p, baseline.get(tag, 0))))
                        after.append((y, visual_predict(fit, x, p)))
            if len(after) > tested:
                diagnostics[tag] = visual_metrics(after[tested:])
            if len(after) > tested and (fit := fit_tag([(p,y,x) for _,p,y,x in rows])):
                weights[tag] = fit
        old, new = visual_metrics(before), visual_metrics(after)
        enabled = bool(weights and len(after) >= 50 and sum(y for y,_ in after) >= 12
                       and new["error"] < old["error"] and new["f1"] >= old["f1"])
        model["groups"][group] = dict(enabled=enabled, trained=sorted(weights), tagMetrics=diagnostics, candidates=len(after), before=old, after=new)
        if enabled:
            model["weights"][group] = weights
    return model


def refresh_visual():
    with database() as db:
        count = db.execute("SELECT count(*) FROM lessons").fetchone()[0]
        if count < 100 or visual_model(db).get("count") == count:
            return
        lessons = db.execute("SELECT digest,votes FROM lessons ORDER BY post").fetchall()
    model = train_visual(lessons)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if [d for d, in db.execute("SELECT digest FROM lessons ORDER BY post")] == [d for d,_ in lessons]:
            db.execute("INSERT OR REPLACE INTO visual_fit VALUES(?,?)", (FIT_VERSION, json.dumps(model)))


def upload_scores(db, pixels, raw, *, compare=False, measurements=None, source_digest=""):
    data = base64.b64decode(pixels, validate=True)
    digest = hashlib.sha256(data).hexdigest()
    features = visual_key(data, raw)
    with _upload_lock:
        _uploads.pop(digest, None)
        _uploads[digest] = (frozenset(raw), features)
        if len(_uploads) > 256:
            del _uploads[next(iter(_uploads))]
    ctx, human = quick_context(db), quick_offsets(db)
    scores = {tag:quick_score(ctx,raw,tag,human) for tag in raw}
    votes = dict(db.execute("SELECT tag,vote FROM upload_feedback WHERE digest=?", (digest,)))
    memory = memory_suggestions(db, digest, features, scores, votes)
    result = dict(scores=scores, uploadDigest=digest, feedback=votes, memory=memory)
    if compare:
        result["danLooks"] = danbooru_looks(db, raw, measurements, source_digest or digest)
    return result


def review_upload(d):
    digest, tag, vote = d.get("digest"), d.get("tag"), d.get("vote")
    if (not isinstance(digest, str) or not isinstance(tag, str)
            or type(vote) is not int or vote not in (-1, 0, 1)):
        raise ValueError("Choose Correct, Incorrect or Undo.")
    with _upload_lock:
        entry = _uploads.get(digest)
        if not entry:
            raise ValueError("Analyze this full image again before reviewing tags.")
        predicted, features = entry
    if tag not in predicted and not re.fullmatch(r"[a-z0-9][a-z0-9_().'!+-]{0,99}", tag):
        raise ValueError("Use one tag with letters, numbers or underscores.")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if tag not in predicted and d.get("missing") is not True and not db.execute(
                "SELECT 1 FROM upload_feedback WHERE digest=? AND tag=?", (digest, tag)).fetchone():
            raise ValueError("Use Add missing tag for a new label.")
        if vote:
            db.execute("INSERT OR REPLACE INTO visual_examples VALUES(?,?)", (digest, json.dumps(features)))
            db.execute("INSERT OR REPLACE INTO upload_feedback VALUES(?,?,?)", (digest, tag, vote))
        else:
            db.execute("DELETE FROM upload_feedback WHERE digest=? AND tag=?", (digest, tag))
            db.execute("DELETE FROM visual_examples WHERE digest=? AND NOT EXISTS "
                       "(SELECT 1 FROM upload_feedback WHERE digest=?)", (digest, digest))
        n = db.execute("SELECT count(*) FROM upload_feedback WHERE tag=?", (tag,)).fetchone()[0]
        paused = bool(db.execute("SELECT 1 FROM paused_tags WHERE tag=?", (tag,)).fetchone())
        return dict(count=n, paused=paused)


def check(pid, digest, raw, tags, learn, *, measurements=None):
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
            # Keep positive labels even when the tagger returned no score.
            visual = sorted(set(tags) & set.union(*LOOK_TAGS.values()))
            if visual:
                db.execute("INSERT OR REPLACE INTO dan_looks VALUES(?,?)",
                           (digest, json.dumps(dict(tags=visual, pixels=measurements or {}))))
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
        pid, hashlib.sha256(img).hexdigest(), out["raw"], tags, d.get("learn") is True,
        measurements=out.get("visualFeatures")
    )
    metadata = getattr(tags, "metadata", set())
    result["visualMeta"] = sorted(metadata & tagger.VISUAL)
    result["otherMeta"] = sorted(metadata - tagger.VISUAL)
    result["preview"] = out["preview"]
    return result


def forget(pid):
    with database() as db:
        db.execute("DELETE FROM dan_looks WHERE digest IN (SELECT digest FROM lessons WHERE post=?)", (pid,))
        db.execute("DELETE FROM lessons WHERE post=?", (pid,))
        return db.execute("SELECT count(*) FROM lessons").fetchone()[0]

# Character learning is independent of general-tag calibration and built-in names.
def profile_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS character_examples(
        post INTEGER PRIMARY KEY, digest TEXT UNIQUE, name TEXT, look TEXT,
        held INTEGER, features TEXT, caption TEXT, ext TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS character_stats(
        name TEXT PRIMARY KEY, summary TEXT, model TEXT)""")


def unit(values):
    norm = math.sqrt(sum(v*v for v in values.values())) or 1
    return {k: v/norm for k, v in values.items()}


def descriptor(parts):
    return {key: unit({k: math.sqrt(v) for k, v in values.items()
                       if k not in ("solo", "1girl", "1boy", "looking_at_viewer")})
            for key, values in parts.items() if values}


def similarity(a, b):
    total = weight = 0
    for key, w in (("tags", 4), ("color", 2), ("detail", 4), ("face", 2), ("eyes", 1)):
        if a.get(key) and b.get(key):
            total += w * sum(v*b[key].get(k, 0) for k, v in a[key].items())
            weight += w
    return round(total / weight, 4) if weight else 0


def models(db):
    return {name: json.loads(model) for name, model in
            db.execute("SELECT name,model FROM character_stats WHERE model!='{}'")}


def rank_profiles(vector, profiles):
    matches = []
    for name, looks in profiles.items():
        score, look = max((similarity(vector, center), label) for label, center in looks.items())
        matches.append(dict(name=name, look=look, score=score))
    return sorted(matches, key=lambda m: (-m["score"], m["name"]))[:3]


def rebuild_profiles(db, name):
    # Compute a separate normalized mean per look, with no held-out images.
    from collections import Counter, defaultdict
    groups = defaultdict(dict)
    counts = {}
    train = held = faces = 0
    for look, test, data in db.execute(
            "SELECT look,held,features FROM character_examples WHERE name=?", (name,)):
        parts = json.loads(data)
        counts.setdefault(look, [0, 0])[test] += 1
        faces += int("face" in parts)
        if test:
            held += 1
            continue
        train += 1
        for key, values in parts.items():
            groups[look].setdefault(key, Counter()).update(values)
    if train + held:
        centers = {look: {k: unit(c) for k, c in parts.items()}
                   for look, parts in groups.items() if counts[look][0] >= 3}
        traits = Counter()
        for group in groups.values():
            traits.update(group.get("tags", {}))
        summary = dict(name=name, train=train, held=held, faces=faces, counts=counts,
                       traits=[k for k, _ in traits.most_common(8)], ready=list(centers))
        db.execute("INSERT OR REPLACE INTO character_stats VALUES(?,?,?)",
                   (name, json.dumps(summary), json.dumps(centers)))
    else:
        db.execute("DELETE FROM character_stats WHERE name=?", (name,))
    # Re-score every holdout against all eligible identities, including competitors.
    profiles = models(db)
    summaries = {k: dict(json.loads(v), hits=0, wrong=0, tested=0, lookHits=0)
                 for k, v in db.execute("SELECT name,summary FROM character_stats")}
    for actual, look, data in db.execute(
            "SELECT name,look,features FROM character_examples WHERE held=1"):
        if actual not in profiles:
            continue
        row = summaries[actual]
        row["tested"] += 1
        best = rank_profiles(json.loads(data), profiles)[0]
        if best["score"] >= 0.70:
            if best["name"] == actual:
                row["hits"] += 1
                row["lookHits"] += int(best["look"] == look)
            else:
                summaries[best["name"]]["wrong"] += 1
    db.executemany("UPDATE character_stats SET summary=? WHERE name=?",
                   [(json.dumps(v), k) for k, v in summaries.items()])


def profile_list(db):
    profile_tables(db)
    return [json.loads(v) for v, in db.execute("SELECT summary FROM character_stats ORDER BY name")]


def character_file(d):
    with database() as db:
        profile_tables(db)
        row = db.execute("SELECT name,look,digest,ext FROM character_examples WHERE post=?",
                         (d["post"],)).fetchone()
    if not row or row[0] != d["name"]:
        raise ValueError("Character example unavailable. Refresh the dashboard.")
    data, _, ext = load(d["post"], row[0], row[1])
    if hashlib.sha256(data).hexdigest() != row[2] or ext != row[3]:
        raise SkipPost("The source image changed. Skipped for review.")
    return dict(content=base64.b64encode(data).decode(), ext=ext)


def character_manifest(d):
    with database() as db:
        profile_tables(db)
        return [dict(post=p, look=l, role="holdout" if h else "train", caption=c)
                for p, l, h, c in db.execute(
                    "SELECT post,look,held,caption FROM character_examples WHERE name=? ORDER BY post",
                    (d["name"],)) if not d.get("look") or l == d["look"]]


def character_find(query):
    q = query.strip().lower().replace(" ", "_")
    if not re.fullmatch(r"[\w][\w.()'!+-]{1,149}", q):
        raise ValueError("Type at least two letters of a character name.")
    rows = artist_api("tags", {
        "search[name_matches]": "*" + q + "*", "search[category]": 4,
        "search[order]": "count", "limit": 12,
        "only": "name,category,post_count,is_deprecated",
    })
    return [dict(name=r["name"], count=r["post_count"]) for r in rows
            if r.get("category") == 4 and not r.get("is_deprecated")
            and r.get("post_count", 0) > 0 and q in r.get("name", "")
            and re.fullmatch(r"[\w][\w.()'!+-]{0,149}", r["name"])]


# Quick Review keeps human decisions apart from the source and test labels.
FACE_TAG = re.compile(r"(^|_)(eyes?|pupils?|eyelashes|eyebrows?|eyeliner|eyelids?|mouth|lips|teeth|smile|blush|nose|fangs?|wink|heterochromia|freckles|frown|face)($|_)")
REVIEW_GROUPS = ("Mixed", "Face and eyes", "Framing", "Lighting", "Rendering", "Style", "Pose", "Clothing")
REVIEW_PATTERNS = {
    "Face and eyes": FACE_TAG,
    "Pose": re.compile(r"standing|sitting|kneeling|squatting|lying|leaning|walking|running|jumping|arms?_|legs?_|hands?_|pose|bending"),
    "Clothing": re.compile(r"shirt|dress|skirt|pants|shorts|jacket|coat|uniform|sleeve|collar|gloves|socks|shoes|boots|hat|ribbon|jewelry|earrings"),
}


def quick_offsets(db, exclude=""):
    return {tag: .8*net/(4+n) for tag, net, n in db.execute(
        "SELECT tag,sum(vote),count(*) FROM quick_votes WHERE vote!=0 AND session!=? GROUP BY tag",
        (exclude,))}


def quick_context(db):
    base = offsets(db)
    paused = {t for t, in db.execute("SELECT tag FROM paused_tags")}
    feedback = {t: .6*net/(4+n) for t, net, n in db.execute(
        "SELECT tag,sum(vote),count(*) FROM upload_feedback GROUP BY tag")}
    fits = {t:(group,fit) for group,weights in visual_model(db).get("weights",{}).items()
            for t,fit in weights.items()}
    return base, paused, feedback, fits, gallery_status(db)["shifts"]


def quick_score(ctx, raw, tag, votes):
    base, paused, feedback, fits, gallery = ctx
    p = raw[tag]
    if tag not in paused:
        if tag in fits and p >= .05:
            group, fit = fits[tag]
            p = visual_predict(fit, visual_features(group, raw, tag), p)
        else:
            p = shift(p, base.get(tag,0))
    p = shift(p, gallery.get(tag,0))
    if tag not in paused:
        p = shift(p, votes.get(tag,0))
        p = shift(p, feedback.get(tag,0))
    return p


def quick_plan(db, group, size):
    if group not in REVIEW_GROUPS or type(size) is not int or size not in (10,25,50,100):
        raise ValueError("Choose a review category and batch size.")
    ctx, human = quick_context(db), quick_offsets(db)
    seen = set(db.execute("SELECT digest,tag FROM quick_votes"))
    ranked = []
    for pid,digest,data in db.execute("SELECT post,digest,votes FROM lessons WHERE post>0 ORDER BY post"):
        labels = json.loads(data)
        raw = {t:round(1-v if v>=0 else -v/.35,4) for t,v in labels.items()}
        best = None
        for t,p in raw.items():
            if (digest,t) in seen or t in ctx[1] or t in ('artist_name','signature','watermark','commentary_request'):
                continue
            if group in FIT_GROUPS and t not in FIT_GROUPS[group]:
                continue
            if group in REVIEW_PATTERNS and not REVIEW_PATTERNS[group].search(t):
                continue
            if p < .12 and labels[t]<0 and t not in ctx[3]:
                continue
            score = quick_score(ctx,raw,t,human)
            guess, listed = score>=.35, labels[t]>=0
            mismatch = guess != listed
            distance = abs(score-.35)
            if not mismatch and distance>.09 and guess==(p>=.35):
                continue
            priority = (2 if mismatch and guess else 1 if mismatch else 0)
            priority += .6*(guess!=(p>=.35)) + .5-min(.5,distance)
            candidate = (priority,t,score,listed)
            if best is None or candidate>best:
                best=candidate
        if best:
            priority,t,score,listed=best
            ranked.append((priority,pid,digest,t,score,listed))
    # Interleave tags to avoid a single common question dominating a batch.
    counts, pool = {}, []
    for rank,pid,digest,t,score,listed in sorted(ranked,reverse=True):
        repeat = counts.get(t,0)
        counts[t] = repeat+1
        pool.append((rank-.28*repeat,dict(post=pid,digest=digest,tag=t,score=score,listed=listed)))
    items=[item for _,item in sorted(pool,key=lambda r:-r[0])[:size]]
    if not items:
        raise ValueError("No more uncertain predictions here. Try another category or learn more posts.")
    return dict(session=secrets.token_hex(16), group=group,
                items=items, answers=[])


def quick_report(db, session):
    # Same independent images and current model on both sides. Only this
    # session's votes differ. Never train on the replay images.
    tags = {t for t, in db.execute("SELECT tag FROM quick_votes WHERE session=? AND vote!=0",(session,))}
    if not tags:
        return dict(images=0,unchanged=True)
    ctx=quick_context(db)
    variants=[quick_offsets(db,session),quick_offsets(db)]
    counts=[[0,0,0],[0,0,0]]
    images=0
    for data, in db.execute("SELECT sample FROM gallery_checks WHERE digest NOT IN (SELECT digest FROM lessons) AND digest NOT IN (SELECT digest FROM quick_votes)"):
        sample=json.loads(data)
        subset=tags.intersection(sample)
        if not subset:
            continue
        images+=1
        raw={t:v[0] for t,v in sample.items()}
        for tag in subset:
            truth=sample[tag][1]
            for votes,row in zip(variants,counts):
                guess=quick_score(ctx,raw,tag,votes)>=.35
                row[0]+=int(guess and truth)
                row[1]+=int(guess)
                row[2]+=int(truth)
    return dict(images=images,counts=counts)


@lru_cache(maxsize=3)
def quick_image(pid,digest,zoom):
    import io
    from PIL import Image,ImageOps
    data,_=load(pid)
    if hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError("The source image has changed. Skip this question.")
    with Image.open(io.BytesIO(data)) as src:
        if src.width*src.height>40000000:
            raise ValueError("Image too large. Skip this question.")
        im=ImageOps.exif_transpose(src).convert("RGB")
    def jpg(img,limit):
        img.thumbnail((limit,limit))
        buf=io.BytesIO()
        img.save(buf,"JPEG",quality=91)
        return 'data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode()
    result={}
    if zoom:
        try:
            import vision
            boxes=vision.Detector().boxes(im,"face")
            if boxes:
                result["face"]=jpg(im.crop(max(boxes,key=lambda b:(b[2]-b[0])*(b[3]-b[1]))),512)
        except (ImportError,ValueError,OSError,RuntimeError):
            pass
    result["image"]=jpg(im,1024)
    return result


_quick_lock=threading.Lock()


def quick_action(d):
    op=d.get("op","state")
    with _quick_lock, database() as db:
        row=db.execute("SELECT data FROM quick_session WHERE id=1").fetchone()
        s=json.loads(row[0]) if row else None
        if op=="start":
            if s and len(s["answers"])<len(s["items"]):
                raise ValueError("Resume the current review first.")
            s=quick_plan(db,d.get("group","Mixed"),d.get("size",25))
        elif not s:
            if op=="state":
                return {}
            raise ValueError("Start a review first.")
        elif op!="state":
            i=len(s["answers"])
            pos=d.get("index")
            # A speculative fetch can arrive just after the preceding vote.
            if op=="image" and type(pos) is int:
                pos+=int(d.get("next") is True)
            if type(pos) is not int or d.get("session")!=s["session"] or (pos!=i and not (op=="image" and pos==i+1)):
                raise ValueError("This review has changed. Reopen Quick Review.")
            if op=="image":
                if pos>=len(s["items"]):
                    raise ValueError("No pending image.")
                item=s["items"][pos]
                args=item["post"],item["digest"],bool(FACE_TAG.search(item["tag"]))
            elif op=="answer" and i<len(s["items"]):
                vote=d.get("vote")
                item=s["items"][i]
                if vote is not None:
                    if type(vote) is not int or vote not in (-1,0,1):
                        raise ValueError("Choose Yes, No or Unsure.")
                    db.execute("INSERT INTO quick_votes VALUES(?,?,?,?)",
                               (item["digest"],item["tag"],vote,s["session"]))
                s["answers"].append(vote)
            elif op=="undo" and i:
                item=s["items"][i-1]
                s["answers"].pop()
                db.execute("DELETE FROM quick_votes WHERE digest=? AND tag=? AND session=?",
                           (item["digest"],item["tag"],s["session"]))
            else:
                raise ValueError("No such review action.")
        if op!="image":
            if op!="state":
                db.execute("INSERT OR REPLACE INTO quick_session VALUES(1,?)",(json.dumps(s),))
                db.commit()
            i=len(s["answers"])
            n=len(s["items"])
            state=dict(session=s["session"],group=s["group"],index=i,total=n)
            if i<n:
                state["tag"]=s["items"][i]["tag"]
            else:
                state["report"]=quick_report(db,s["session"])
            if i:
                last=s["items"][i-1]
                state["last"]=dict(tag=last["tag"],score=last["score"],listed=last["listed"],vote=s["answers"][-1])
            return state
    # No database locks during network or image work.
    return quick_image(*args)
