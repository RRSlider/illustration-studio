"""Read public gallery metadata or user-authorized pages through official endpoints."""

import ssl
import html, json, os, re, threading, time, secrets, base64
from urllib import request, parse, error
from postcheck import client

guard = threading.Lock()
pages = {}
last = {}


def identify(value):
    u = parse.urlsplit(value.strip())
    if u.scheme == "https" and u.netloc.lower() == "nhentai.net":
        m = re.fullmatch(r"/g/([1-9][0-9]{0,11})(?:/[1-9][0-9]*)?/?", u.path)
        if m:
            return ("nh", int(m[1]), None)
    if u.scheme == "https" and u.netloc.lower() == "e-hentai.org":
        m = re.fullmatch(r"/g/([1-9][0-9]{0,11})/([a-fA-F0-9]{10})/?", u.path)
        if m:
            return ("eh", int(m[1]), m[2])
    raise ValueError(
        "Use an HTTPS gallery link from nhentai.net/g/ or e-hentai.org/g/."
    )


class GalleryConnectionError(ValueError):
    """A connection failed before a usable response arrived."""


class PreviewConnectionError(GalleryConnectionError):
    """Only the individual image transfer failed."""


def fetch(url, body=None, key=None, image=False, markup=False):
    headers = {"User-Agent": "IllustrationStudio/1.0 (local gallery reference tool)"}
    if key:
        headers["Authorization"] = "Key " + key
    if body:
        headers["Content-Type"] = "application/json"
    limit = 25000000 if image else 3000000
    host = parse.urlsplit(url).hostname
    delay = last.get(host, 0) - time.monotonic()
    if delay > 0:
        time.sleep(delay)
    last[host] = time.monotonic() + 1.5
    try:
        req = request.Request(url, json.dumps(body).encode() if body else None, headers)
        with client.open(req, timeout=25) as r:
            if image and r.headers.get_content_type() not in (
                "image/jpeg",
                "image/png",
                "image/webp",
            ):
                raise ValueError("Expected a supported image.")
            data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Response too large for gallery import.")
        if markup:
            return data.decode("utf-8", "replace")
        return data if image else json.loads(data)
    except error.HTTPError as e:
        e.close()
        if e.code == 429:
            last[host] = time.monotonic() + 60
        raise ValueError(
            f"Gallery server returned HTTP {e.code}. Check access or retry later."
        ) from None
    except OSError as exc:
        reason = getattr(exc, "reason", exc)
        target = "Preview server" if image else "Gallery server"
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise ValueError(f"{target} certificate could not be verified.") from None
        if isinstance(reason, ssl.SSLError):
            message = f"{target} HTTPS connection failed."
        elif isinstance(reason, TimeoutError):
            message = f"{target} timed out."
        else:
            message = f"Could not connect to the {target.lower()}."
        failure = PreviewConnectionError if image else GalleryConnectionError
        raise failure(message + " Retry later.") from None
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("Gallery server returned unreadable metadata.") from None


def lookup(value, api_key=""):
    kind, gid, token = identify(value)
    if kind == "eh":
        data = fetch(
            "https://api.e-hentai.org/api.php",
            {"method": "gdata", "gidlist": [[gid, token]], "namespace": 1},
        )
        item = data["gmetadata"][0]
        if "error" in item or int(item["gid"]) != gid:
            raise ValueError("Gallery unavailable.")
        return dict(
            site="E-Hentai",
            id=gid,
            title=html.unescape(item["title"]),
            tags=item.get("tags", []),
            count=int(item["filecount"]),
            pages=[],
        )
    key = (api_key or os.environ.get("NHENTAI_API_KEY", "")).strip()
    if key.startswith("Key "):
        key = key[4:].strip()
    if key and not re.fullmatch(r"[!-~]{1,512}", key):
        raise ValueError("Enter only the API key. No spaces or line breaks.")
    if not key:
        raise ValueError(
            "Enter your nhentai API key in the masked key field, or attach a local folder."
        )
    data = fetch(f"https://nhentai.net/api/v2/galleries/{gid}", key=key)
    if data["id"] != gid:
        raise ValueError("Unexpected gallery response.")
    title = data["title"]
    result = dict(
        site="nhentai",
        id=gid,
        title=title.get("english") or title.get("pretty") or title.get("japanese"),
        tags=[t["type"] + ":" + t["name"] for t in data["tags"]],
        count=data["num_pages"],
        pages=[],
    )
    for page in data.get("pages", []):
        path = page["path"].lstrip("/")
        if (
            not re.fullmatch(r"[a-zA-Z0-9_/-]+\.(?:png|webp|jpe?g)", path)
            or page["width"] * page["height"] > 40000000
        ):
            continue
        handle = secrets.token_hex(16)
        pages[handle] = (time.monotonic() + 3600, path)
        result["pages"].append(dict(number=int(page["number"]), handle=handle))
    return result


def action(d):
    if d["action"] == "galleryIndex":
        return scan_index(d["url"], d["index"])
    if d["action"] == "galleryPreview":
        return public_page(d["url"], d["number"])
    with guard:
        for h in list(pages):
            if pages[h][0] < time.monotonic():
                del pages[h]
        if d["action"] == "gallerySource":
            return lookup(d["url"], d.get("apiKey", ""))
        if d["handle"] not in pages:
            raise ValueError("Reload gallery details to refresh the page list.")
        path = pages[d["handle"]][1]
        data = fetch("https://i1.nhentai.net/" + path, image=True)
        return dict(
            content=base64.b64encode(data).decode("ascii"),
            extension=path.split(".")[-1],
        )


# User-selected pages only. No cookies, login, alternate hosts or bulk traversal.
from html.parser import HTMLParser


class GalleryHTML(HTMLParser):
    def __init__(self, gid):
        super().__init__()
        self.gid = gid
        self.links = {}
        self.image = None
        self.retry_token = None

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "a":
            if d.get("id") == "loadfail":
                # Read only the site's same-page retry token. Never execute script.
                retry = re.fullmatch(
                    r"""\s*(?:return\s+)?nl\(['"]([a-zA-Z0-9_-]{1,80})['"]\);?\s*""",
                    d.get("onclick") or "",
                )
                if retry:
                    self.retry_token = retry[1]
            href = d.get("href") or ""
            m = re.fullmatch(
                r"https://e-hentai\.org/s/[a-f0-9]{10}/"
                + str(self.gid)
                + r"-([1-9]\d{0,5})",
                href,
            )
            if m:
                self.links[int(m[1])] = href
        elif tag == "img" and d.get("id") == "img":
            self.image = d.get("src")


def gallery_html(url, gid):
    parser = GalleryHTML(gid)
    try:
        markup = fetch(url, markup=True)
    except GalleryConnectionError:
        # Retry a transient listing/page failure once, never an HTTP or certificate error.
        time.sleep(3)
        markup = fetch(url, markup=True)
    parser.feed(markup)
    return parser


def image_url(url):
    u = parse.urlsplit(url or "")
    if (
        u.scheme != "https"
        or not re.fullmatch(
            r"(?:[a-z0-9-]+\.)+hath\.network(?::[1-9]\d{3,4})?|ehgt\.org", u.netloc
        )
        or not u.path.startswith(("/h/", "/om/", "/im/"))
        or u.port
        and u.port > 65535
    ):
        raise ValueError(
            "Online preview unavailable from this host. Attach local images instead."
        )
    return url


def public_page(value, number):
    kind, gid, token = identify(value)
    if kind != "eh" or type(number) is not int or not 1 <= number <= 100000:
        raise ValueError("Choose a valid page.")
    base = f"https://e-hentai.org/g/{gid}/{token}/"
    with guard:
        index = (number - 1) // 20
        hit = indexes.get((gid, token, index))
        links = (
            hit[1]
            if hit and time.monotonic() - hit[0] < 3600
            else gallery_html(base + (f"?p={index}" if index else ""), gid).links
        )
        if number not in links:
            raise ValueError(
                "Page is unavailable in the public gallery. Check access or attach local images."
            )
        page_url = links[number]
        page = gallery_html(page_url, gid)
        if not page.image:
            raise ValueError("No public preview on this page. Attach a local copy.")
        attempted = set()
        while True:
            try:
                data = fetch(image_url(page.image), image=True)
                break
            except PreviewConnectionError:
                token = page.retry_token
                if not token or token in attempted or len(attempted) >= 2:
                    raise
                attempted.add(token)
                page = gallery_html(page_url + "?" + parse.urlencode({"nl": token}), gid)
                if not page.image:
                    raise
        ext = (
            "jpg"
            if data.startswith(b"\xff\xd8\xff")
            else (
                "png"
                if data.startswith(b"\x89PNG\r\n\x1a\n")
                else "webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None
            )
        )
        if not ext:
            raise ValueError("The server did not provide a supported preview.")
        return dict(
            number=number, extension=ext, content=base64.b64encode(data).decode("ascii")
        )


indexes = {}


def scan_index(value, index):
    kind, gid, token = identify(value)
    if kind != "eh" or type(index) is not int or not 0 <= index < 5000:
        raise ValueError("Invalid gallery index.")
    url = f"https://e-hentai.org/g/{gid}/{token}/"
    with guard:
        now = time.monotonic()
        k = (gid, token, index)
        for key in list(indexes):
            if now - indexes[key][0] > 3600:
                del indexes[key]
        if k not in indexes:
            listing = gallery_html(url + (f"?p={index}" if index else ""), gid)
            if not listing.links:
                raise ValueError("No accessible image links on this gallery page.")
            if len(indexes) >= 512:
                indexes.pop(next(iter(indexes)))
            indexes[k] = (now, listing.links)
        return {"numbers": sorted(indexes[k][1])}


# Title watches use a separate table from the image queue and never store images.
import unicodedata
from postcheck import database as watch_db


class TitleResults(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = {}
        self.cursor = self.link = self.title = None

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "a":
            href = d.get("href") or ""
            self.link = re.fullmatch(r"https://e-hentai\.org/g/([1-9]\d{0,11})/([a-f0-9]{10})/", href)
            if d.get("id") == "unext":
                cursor = parse.parse_qs(parse.urlsplit(href).query).get("next", [""])[0]
                if re.fullmatch(r"[1-9]\d{0,11}", cursor):
                    self.cursor = cursor
        if tag == "div" and self.link and "glink" in (d.get("class") or "").split():
            self.title = []

    def handle_data(self, data):
        if self.title is not None:
            self.title.append(data)

    def handle_endtag(self, tag):
        if tag == "div" and self.title is not None and self.link:
            title = "".join(self.title).strip()
            if title:
                self.rows[int(self.link[1])] = (self.link[0], title[:1024])
            self.title = None
        if tag == "a":
            self.link = self.title = None


def fold(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def search_titles(rule):
    terms = [rule["words"]] if rule["phrase"] else rule["words"].split()
    omitted = [fold(x) for x in rule["exclude"].split(",") if x.strip()]
    query = " ".join('title:"' + t + '"' if " " in t else "title:" + t for t in terms)
    results, visited = {}, set()
    cursor = None
    for _ in range(rule["depth"]):
        params = {"f_search": query}
        if cursor:
            params["next"] = cursor
        with guard:
            text = fetch("https://e-hentai.org/?" + parse.urlencode(params), markup=True)
        page = TitleResults()
        page.feed(text)
        if not page.rows:
            if "No hits found" in text:
                break
            raise ValueError("No readable gallery list. The site may be limiting requests.")
        for gid, row in page.rows.items():
            title = fold(row[1])
            if all(fold(t) in title for t in terms) and not any(x in title for x in omitted):
                results[gid] = row
        cursor = page.cursor
        if not cursor:
            break
        if cursor in visited:
            raise ValueError("Repeated search page. Retry later.")
        visited.add(cursor)
    return results


def watch_init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS title_rules(
        id INTEGER PRIMARY KEY AUTOINCREMENT, config TEXT UNIQUE, enabled INTEGER DEFAULT 1,
        due INTEGER DEFAULT 0, checked INTEGER DEFAULT 0, lease INTEGER DEFAULT 0,
        error TEXT DEFAULT '')""")
    db.execute("""CREATE TABLE IF NOT EXISTS title_hits(
        rule INTEGER, gid INTEGER, link TEXT, title TEXT, stamp INTEGER,
        unread INTEGER, pending INTEGER, PRIMARY KEY(rule,gid))""")


def watch_config(d):
    words = " ".join(d["words"].split())
    exclude = d.get("exclude","").strip()
    if not 1 <= len(words) <= 120 or len(exclude)>240 or any(c in words for c in '":|\n') or any(t.startswith("-") for t in words.split()):
        raise ValueError("Enter plain title words. Use the separate field for exclusions.")
    for k, limit in (("depth",20),("hours",168),("images",100)):
        if type(d[k]) is not int or not 1 <= d[k] <= limit:
            raise ValueError(f"Choose a value from 1 to {limit} for {k}.")
    if d["mode"] not in ("notify","study","dataset","match"):
        raise ValueError("Choose an action for new matches.")
    return dict(words=words, exclude=exclude, phrase=d.get("phrase") is True,
                allGallery=d.get("allGallery", True) is True, depth=d["depth"], hours=d["hours"], mode=d["mode"], images=d["images"])


def search_due():
    now = int(time.time())
    with watch_db() as db:
        watch_init(db)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT id,config,checked FROM title_rules
            WHERE enabled=1 AND due<=? AND lease<=? ORDER BY due,id LIMIT 1""",(now,now)).fetchone()
        if not row:
            return None
        rid, raw, checked = row
        lease = now + 900
        db.execute("UPDATE title_rules SET lease=? WHERE id=?", (lease,rid))
    rule = json.loads(raw)
    try:
        hits = search_titles(rule)
    except Exception as exc:
        msg = str(exc) if isinstance(exc, ValueError) else "Search failed. Retrying later."
        with watch_db() as db:
            db.execute("UPDATE title_rules SET error=?,lease=0,due=? WHERE id=? AND lease=?",
                       (msg[:180],int(time.time())+3600,rid,lease))
        return 0
    now = int(time.time())
    with watch_db() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM title_rules WHERE id=? AND enabled=1 AND lease=?", (rid,lease)).fetchone():
            return 0
        count = 0
        for gid,(link,title) in hits.items():
            new = bool(checked)
            count += db.execute("INSERT OR IGNORE INTO title_hits VALUES(?,?,?,?,?,?,?)",
                                (rid,gid,link,title,now,new,new and rule["mode"]!="notify")).rowcount
        db.execute("UPDATE title_rules SET due=?,checked=?,lease=0,error='' WHERE id=?",
                   (now+rule["hours"]*3600,now,rid))
        return count if checked else 0


def dispatch_watch(st):
    import batch
    with batch.mutex:
        with watch_db() as db:
            db.execute("BEGIN IMMEDIATE")
            for rule,link,raw in db.execute("""SELECT rule,link,config FROM title_hits JOIN title_rules ON rule=id
                    WHERE pending=1 AND enabled=1""").fetchall():
                if json.loads(raw)["mode"]=="match":
                    batch.enqueue_pages(db,link)
                    db.execute("UPDATE title_hits SET pending=0 WHERE rule=? AND link=?",(rule,link))
        if batch.load() or (batch.worker and batch.worker.is_alive()):
            return
        with watch_db() as db:
            rows = db.execute("""SELECT rule,link,config FROM title_hits JOIN title_rules ON rule=id
                 WHERE pending=1 AND enabled=1 ORDER BY stamp,rule LIMIT 50""").fetchall()
        if not rows:
            return
        rid,_,raw = rows[0]
        rule = json.loads(raw)
        links = list(dict.fromkeys(link for r,link,_ in rows if r==rid))
        batch.action(st,dict(action="batchStart", links="\n".join(links),
                             pages=rule["images"], allGallery=rule.get("allGallery", False), mode=rule["mode"]))
        with watch_db() as db:
            db.executemany("UPDATE title_hits SET pending=0 WHERE link=?", [(x,) for x in links])


def watch_loop(st, halted):
    import batch
    threading.Thread(target=batch.page_loop,args=(st,halted),daemon=True).start()
    while not halted.is_set():
        try:
            if search_due() is not None:
                continue
            dispatch_watch(st)
        except Exception:
            # Leave the delivery pending if the model or queue is unavailable.
            pass
        halted.wait(15)


def search_once(d):
    rule = watch_config(dict(d, mode="notify", hours=1, images=1))
    return [dict(link=url, title=title) for url,title in search_titles(rule).values()]


def watch_action(d):
    op = d["action"]
    rid = d.get("id")
    now = int(time.time())
    with watch_db() as db:
        watch_init(db)
        if op == "watchAdd":
            rule = watch_config(d)
            if not db.execute("INSERT OR IGNORE INTO title_rules(config) VALUES(?)", (json.dumps(rule),)).rowcount:
                raise ValueError("This watch already exists.")
        elif op == "watchMode":
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT config FROM title_rules WHERE id=?",(rid,)).fetchone()
            if not row or d["mode"] not in ("match","notify"):
                raise ValueError("Check the watch and action.")
            config=json.loads(row[0])
            config["mode"]=d["mode"]
            db.execute("UPDATE title_rules SET config=? WHERE id=?",(json.dumps(config),rid))
            if d["mode"]=="notify":
                db.execute("UPDATE title_hits SET pending=0 WHERE rule=?",(rid,))
        elif op == "watchRemove":
            db.execute("DELETE FROM title_rules WHERE id=?", (rid,))
            db.execute("DELETE FROM title_hits WHERE rule=?", (rid,))
        elif op == "watchToggle":
            db.execute("UPDATE title_rules SET enabled=1-enabled,lease=0 WHERE id=?", (rid,))
        elif op == "watchNow":
            db.execute("UPDATE title_rules SET due=0 WHERE id=? AND enabled=1 AND lease<=?",(rid,now))
        elif op == "watchRead":
            db.execute("UPDATE title_hits SET unread=0 WHERE rule=?", (rid,))
        elif op == "watchList":
            offset = d.get("offset",0)
            if type(offset)!=int or offset<0 or offset>10000000:
                raise ValueError("Invalid page.")
            return [dict(link=link,title=title,unread=new,pending=pending) for link,title,new,pending in
                    db.execute("""SELECT link,title,unread,pending FROM title_hits WHERE rule=?
                       ORDER BY unread DESC,stamp DESC,gid DESC LIMIT 25 OFFSET ?""",(rid,offset))]
        elif op != "watchState":
            raise ValueError("Unknown watch action.")
        rules = []
        for i,raw,on,due,checked,lease,err in db.execute("SELECT * FROM title_rules ORDER BY id DESC"):
            total,unread,pending=db.execute("SELECT count(*),sum(unread),sum(pending) FROM title_hits WHERE rule=?",(i,)).fetchone()
            rules.append(dict(id=i,**json.loads(raw),enabled=on,due=due,checked=checked,
                              searching=lease>now,error=err,total=total,unread=unread or 0,pending=pending or 0))
        return dict(rules=rules)
