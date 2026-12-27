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
        with db:
            yield db
    finally:
        db.close()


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
                    if name not in ("Eyes","Face","Hair","Colors","Rendering","Composition","Linework","Lighting") or not isinstance(row,list) or len(row)>64 or any(x is not None and (type(x) not in (int,float) or not -20<=x<=20) for x in row):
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
                for name, vec in json.loads(measures).items():
                    group = profile.setdefault(name,dict(n=0,values=[]))
                    group["n"] += 1
                    for i,x in enumerate(vec):
                        if len(group["values"])<=i:
                            group["values"].append([0,0])
                        if x is not None:
                            group["values"][i][0] += x
                            group["values"][i][1] += 1
            for group in profile.values():
                group["values"] = [round(x/n,4) if n else None for x,n in group["values"]]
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
        if op == "forgetArtist":
            db.execute("DELETE FROM artist_samples WHERE project=?", (pid,))
            db.execute("DELETE FROM artist_studies WHERE project=?", (pid,))
            return True
        if op == "delete":
            for table in ("links", "assets", "revisions", "batches", "artist_studies", "artist_samples"):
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
        for table in ("links", "revisions"):
            db.execute(
                f"DELETE FROM {table} WHERE project=? AND revision<?", (pid, rev - 1)
            )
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
