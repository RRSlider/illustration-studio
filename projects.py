"""Desktop-only local project library. Assets are immutable, revisions commit atomically."""

import json
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

root = Path.home() / ".local/share/illustration-studio-dev/projects"
MAX = 64 * 1024 * 1024


def key(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{32}", value):
        raise ValueError("Invalid project or asset ID.")
    return value


@contextmanager
def database():
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(root / "library.sqlite", timeout=15)
    try:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("""CREATE TABLE IF NOT EXISTS revisions(
            project TEXT, revision INTEGER, title TEXT, stamp REAL, clean INTEGER,
            payload BLOB, PRIMARY KEY(project,revision))""")
        db.execute("""CREATE TABLE IF NOT EXISTS assets(
            project TEXT, id TEXT, stamp REAL, data BLOB, PRIMARY KEY(project,id))""")
        db.execute(
            """CREATE TABLE IF NOT EXISTS links(
            project TEXT, revision INTEGER, id TEXT, PRIMARY KEY(project,revision,id))"""
        )
        db.execute("CREATE TABLE IF NOT EXISTS batches(project TEXT PRIMARY KEY, plans TEXT)")
        db.execute("""CREATE TABLE IF NOT EXISTS artist_studies(
            project TEXT, scan TEXT, images INTEGER, counts TEXT,
            PRIMARY KEY(project,scan))""")
        db.execute("""CREATE TABLE IF NOT EXISTS artist_samples(
            project TEXT, digest TEXT, tags TEXT, measures TEXT, PRIMARY KEY(project,digest))""")
        db.execute("CREATE TABLE IF NOT EXISTS retention(project TEXT PRIMARY KEY, count INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS bookmarks(project TEXT, revision INTEGER, name TEXT, PRIMARY KEY(project,revision))")
        with db:
            yield db
    finally:
        db.close()


def accumulate(group, vec):
    group["n"] = group.get("n",0)+1
    values = group.setdefault("values",[])
    for i,x in enumerate(vec):
        if len(values)<=i:
            values.append([0,0])
        if x is not None:
            values[i][0] += x
            values[i][1] += 1


def latest(db, pid):
    return db.execute(
        "SELECT coalesce(max(revision),0) FROM revisions WHERE project=?", (pid,)
    ).fetchone()[0]


def record_artist(pid, scan, images, counts, samples=None):
    """One cumulative snapshot per scan, including repeated watch passes."""
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if images and latest(db, key(pid)):
            if samples is not None:
                for digest,tags,measure in samples:
                    db.execute("""INSERT INTO artist_samples VALUES(?,?,?,?)
                        ON CONFLICT(project,digest) DO UPDATE SET tags=excluded.tags,
                        measures=CASE WHEN excluded.measures='{}' THEN measures ELSE excluded.measures END""",
                        (pid,digest,json.dumps(tags),json.dumps(measure)))
                images, counts = 0, {}
            db.execute("INSERT OR REPLACE INTO artist_studies VALUES(?,?,?,?)",
                       (pid, key(scan), images, json.dumps(counts)))


def retention(db,pid):
    row = db.execute("SELECT count FROM retention WHERE project=?", (pid,)).fetchone()
    return row[0] if row else 2


def prune(db,pid):
    keep = retention(db,pid)
    # Revision numbers can have gaps after a named snapshot is unpinned.
    for table in ("links","revisions"):
        db.execute(f"""DELETE FROM {table} WHERE project=? AND revision NOT IN
            (SELECT revision FROM revisions WHERE project=? ORDER BY revision DESC LIMIT ?)
            AND revision NOT IN (SELECT revision FROM bookmarks WHERE project=?)""",
            (pid,pid,keep,pid))


def dispatch(route, data):
    if route == "list":
        with database() as db:
            rows = db.execute(
                """SELECT project,revision,title,stamp,clean FROM revisions
                                 ORDER BY stamp DESC, revision DESC"""
            )
            return [
                dict(id=p, rev=r, title=t, stamp=s, clean=bool(c))
                for p, r, t, s, c in rows
            ]
    op, pid, arg = route.split("/")
    key(pid)
    with database() as db:
        if op == "measure":
            payload = json.loads(data)
            if not latest(db,pid):
                raise ValueError("Save this project first.")
            for digest,measure in payload.items():
                if not re.fullmatch("[a-f0-9]{64}",digest) or not isinstance(measure,dict):
                    raise ValueError("Invalid image profile.")
                for name,row in measure.items():
                    if name not in ("Eyes","Face","Hair","Colors","Rendering","Composition","Linework","Lighting","Contour","Lids","View") or not isinstance(row,list) or len(row)>64 or any(x is not None and (type(x) not in (int,float) or not -20<=x<=20) for x in row):
                        raise ValueError("Invalid visual measurement.")
                db.execute("""INSERT INTO artist_samples VALUES(?,?,NULL,?)
                    ON CONFLICT(project,digest) DO UPDATE SET measures=excluded.measures""",
                    (pid,digest,json.dumps(measure)))
            return True
        if op == "artist":
            from collections import Counter
            totals = Counter()
            images = scans = 0
            for n, counts in db.execute(
                "SELECT images,counts FROM artist_studies WHERE project=?", (pid,)
            ):
                totals.update(json.loads(counts))
                images += n
                scans += 1
            profile = {}
            for tags, measures in db.execute("SELECT tags, measures FROM artist_samples WHERE project=?",(pid,)):
                if tags is not None:
                    images += 1
                    totals.update(json.loads(tags))
                measurements = json.loads(measures)
                view = measurements.pop("View", [])
                for name, vec in measurements.items():
                    accumulate(profile.setdefault(name, {}), vec)
                    if view and view[0] in (1,2,3,4,5,6) and name in ("Eyes","Lids","Face","Contour"):
                        groups = profile[name].setdefault("views",{})
                        accumulate(groups.setdefault(str(int(view[0])), {}), vec)
            for group in profile.values():
                for part in [group,*group.get("views",{}).values()]:
                    part["values"] = [round(x/n,4) if n else None for x,n in part["values"]]
            result = dict(images=images, scans=scans, counts=dict(totals))
            if profile:
                result["profile"] = profile
            return result
        if op == "put":
            db.execute(
                "INSERT INTO assets VALUES(?,?,?,?)", (pid, key(arg), time.time(), data)
            )
            return True
        if op == "get":
            row = db.execute(
                "SELECT data FROM assets WHERE project=? AND id=?", (pid, key(arg))
            ).fetchone()
            if not row:
                raise ValueError("Missing image. Try the previous revision.")
            return row[0]
        rev = int(arg)
        if op == "storage":
            size, unused = db.execute("""SELECT coalesce(sum(length(data)),0),
                coalesce(sum(CASE WHEN id NOT IN (SELECT id FROM links WHERE project=?)
                AND stamp<? THEN length(data) ELSE 0 END),0) FROM assets WHERE project=?""",
                (pid,time.time()-86400,pid)).fetchone()
            return dict(size=size,unused=unused,keep=retention(db,pid),
                        pins=dict(db.execute("SELECT revision,name FROM bookmarks WHERE project=?",(pid,))))
        if op == "read":
            row = db.execute(
                "SELECT payload FROM revisions WHERE project=? AND revision=?",
                (pid, rev),
            ).fetchone()
            if not row:
                raise ValueError("Revision no longer available. Refresh Projects.")
            return row[0]
        db.execute("BEGIN IMMEDIATE")
        if latest(db, pid) != rev:
            raise ValueError(
                "Another window changed this project. Save a copy to keep your edits."
            )
        if op == "history":
            cfg=json.loads(data)
            keep=cfg["keep"]
            if type(keep) is not int or not 2<=keep<=50:
                raise ValueError("Keep 2 to 50 revisions.")
            db.execute("INSERT OR REPLACE INTO retention VALUES(?,?)",(pid,keep))
            if "pin" in cfg:
                n=cfg["pin"]
                if not db.execute("SELECT 1 FROM revisions WHERE project=? AND revision=?", (pid,n)).fetchone():
                    raise ValueError("Refresh the project history.")
                name=cfg["name"].strip()[:100]
                if name:
                    db.execute("INSERT OR REPLACE INTO bookmarks VALUES(?,?,?)",(pid,n,name))
                else:
                    db.execute("DELETE FROM bookmarks WHERE project=? AND revision=?",(pid,n))
            prune(db,pid)
            if cfg.get("cleanup") is True:
                db.execute("""DELETE FROM assets WHERE project=? AND stamp<? AND id NOT IN
                    (SELECT id FROM links WHERE project=?)""",(pid,time.time()-86400,pid))
            return True
        if op == "forgetArtist":
            db.execute("DELETE FROM artist_samples WHERE project=?", (pid,))
            db.execute("DELETE FROM artist_studies WHERE project=?", (pid,))
            return True
        if op == "delete":
            for table in ("links", "assets", "revisions", "batches", "artist_studies", "artist_samples", "retention", "bookmarks"):
                db.execute(f"DELETE FROM {table} WHERE project=?", (pid,))
            return True
        if op not in ("save", "close"):
            raise ValueError("Unknown project action.")
        doc = json.loads(data)
        if doc.get("version") != 1 or not isinstance(doc.get("assets"), list):
            raise ValueError("Unsupported workspace version.")
        ids = {key(i) for i in doc["assets"]}
        existing = {
            i for i, in db.execute("SELECT id FROM assets WHERE project=?", (pid,))
        }
        if ids - existing:
            raise ValueError("Incomplete image transfer. Your previous save is safe.")
        title = str(doc["title"]).strip()[:80] or "Untitled"
        if (
            rev
            and db.execute(
                "SELECT payload=? FROM revisions WHERE project=? AND revision=?",
                (data, pid, rev),
            ).fetchone()[0]
        ):
            db.execute(
                "UPDATE revisions SET clean=? WHERE project=? AND revision=?",
                (op == "close", pid, rev),
            )
            return rev
        rev += 1
        db.execute(
            "INSERT INTO revisions VALUES(?,?,?,?,?,?)",
            (pid, rev, title, time.time(), op == "close", data),
        )
        db.executemany("INSERT INTO links VALUES(?,?,?)", ((pid, rev, i) for i in ids))
        prune(db,pid)
        db.execute(
            """DELETE FROM assets WHERE project=? AND stamp<? AND id NOT IN
                      (SELECT id FROM links WHERE project=?)""",
            (pid, time.time() - 86400, pid),
        )
        return rev


def batch(pid, remaining=None):
    """Checkpoint desktop plans separately from transferable project revisions."""
    with database() as db:
        if remaining is None:
            row = db.execute("SELECT plans FROM batches WHERE project=?", (key(pid),)).fetchone()
            return json.loads(row[0]) if row else []
        if remaining:
            db.execute("INSERT OR REPLACE INTO batches VALUES (?,?)",
                       (key(pid), json.dumps(remaining)))
        else:
            db.execute("DELETE FROM batches WHERE project=?", (key(pid),))


# Backups contain only retained workspace data. Device settings and live queues stay local.
def backup(pid, path):
    import zipfile
    with database() as db:
        db.execute("BEGIN")
        rev = latest(db,key(pid))
        if not rev:
            raise ValueError("Save the project first.")
        with zipfile.ZipFile(path,"x",allowZip64=True) as archive:
            manifest = dict(version=1,keep=retention(db,pid),revisions=[],
                            pins=dict(db.execute("SELECT revision,name FROM bookmarks WHERE project=?",(pid,))))
            for n,stamp,payload in db.execute("SELECT revision,stamp,payload FROM revisions WHERE project=? ORDER BY revision",(pid,)):
                archive.writestr(f"versions/{n}.json",payload)
                manifest["revisions"].append([n,stamp])
            for ident,data in db.execute("SELECT id,data FROM assets WHERE project=? AND id IN (SELECT id FROM links WHERE project=?)",(pid,pid)):
                archive.writestr("assets/"+key(ident),data)
            for table,cols in (("artist_studies","scan,images,counts"),("artist_samples","digest,tags,measures")):
                with archive.open(table+".jsonl","w",force_zip64=True) as out:
                    for row in db.execute(f"SELECT {cols} FROM {table} WHERE project=?",(pid,)):
                        out.write((json.dumps(row)+"\n").encode())
            archive.writestr("workspace.json",json.dumps(manifest))


def restore(path):
    import uuid, zipfile
    pid = uuid.uuid4().hex
    now = time.time()
    with zipfile.ZipFile(path) as archive, database() as db:
        def read(name):
            info=archive.getinfo(name)
            if info.file_size>MAX or info.compress_type!=zipfile.ZIP_STORED:
                raise ValueError("Invalid workspace file size or format.")
            return archive.read(info)
        manifest=json.loads(read("workspace.json"))
        keep=manifest["keep"]
        if manifest["version"]!=1 or type(keep)!=int or not 2<=keep<=50:
            raise ValueError("Choose a Studio workspace backup.")
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO retention VALUES(?,?)",(pid,keep))
        assets=set()
        rev=0
        for n,stamp in manifest["revisions"]:
            if type(n)!=int or n<=rev or not isinstance(stamp,(float,int)):
                raise ValueError("Invalid history order.")
            doc=json.loads(read(f"versions/{n}.json"))
            if doc["version"]!=1 or not isinstance(doc["assets"],list) or not isinstance(doc["settings"],dict):
                raise ValueError("Unsupported saved workspace.")
            doc["title"]=(str(doc["title"])[:65]+" · restored")
            doc["linkedStudy"]=""
            payload=json.dumps(doc,ensure_ascii=False).encode()
            if len(payload)>MAX:
                raise ValueError("Workspace metadata exceeds the project limit.")
            db.execute("INSERT INTO revisions VALUES (?,?,?,?,?,?)",(pid,n,doc["title"],stamp,1,payload))
            pin=manifest["pins"].get(str(n))
            if pin:
                db.execute("INSERT INTO bookmarks VALUES(?,?,?)",(pid,n,str(pin)[:100]))
            for ident in set(doc["assets"]):
                if ident not in assets:
                    db.execute("INSERT INTO assets VALUES(?,?,?,?)",(pid,key(ident),now,read("assets/"+ident)))
                    assets.add(ident)
                db.execute("INSERT INTO links VALUES(?,?,?)",(pid,n,ident))
            rev=n
        if not rev:
            raise ValueError("Empty project backup.")
        for table in ("artist_studies","artist_samples"):
            with archive.open(table+".jsonl") as stream:
                while line:=stream.readline(1024*1024):
                    a,b,c=json.loads(line)
                    if table=="artist_studies":
                        key(a)
                        if type(b)!=int or b<0 or not isinstance(json.loads(c),dict):
                            raise ValueError("Invalid study.")
                    elif not re.fullmatch("[0-9a-f]{64}",a) or (b is not None and not isinstance(json.loads(b),list)) or not isinstance(json.loads(c),dict):
                        raise ValueError("Invalid profile.")
                    db.execute(f"INSERT INTO {table} VALUES(?,?,?,?)",(pid,a,b,c))
        db.execute("UPDATE revisions SET stamp=? WHERE project=? AND revision=?",(now,pid,rev))
    return pid, rev
