"""Read public gallery metadata or user-authorized pages through official endpoints."""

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
        if e.code == 429:
            last[host] = time.monotonic() + 60
        raise ValueError(
            f"Gallery server returned HTTP {e.code}. Check access or retry later."
        ) from None
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise ValueError(
            "Gallery source unavailable. You can still add a local folder."
        ) from None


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

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "a":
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
    parser.feed(fetch(url, markup=True))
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
        page = gallery_html(links[number], gid)
        if not page.image:
            raise ValueError("No public preview on this page. Attach a local copy.")
        data = fetch(image_url(page.image), image=True)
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
