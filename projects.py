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
        with db:
            yield db
    finally:
        db.close()


def latest(db, pid):
    return db.execute(
        "SELECT coalesce(max(revision),0) FROM revisions WHERE project=?", (pid,)
    ).fetchone()[0]


def record_artist(pid, scan, images, counts):
    """One cumulative snapshot per scan, including repeated watch passes."""
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if images and latest(db, key(pid)):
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
            return dict(images=images, scans=scans, counts=dict(totals))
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
            db.execute("DELETE FROM artist_studies WHERE project=?", (pid,))
            return True
        if op == "delete":
            for table in ("links", "assets", "revisions", "batches", "artist_studies"):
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
