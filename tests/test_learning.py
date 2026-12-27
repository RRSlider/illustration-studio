"""Offline dashboard, migration and automatic rollback checks."""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import batch
import postcheck
import studio


def queue(mode="learn"):
    return batch.create(dict(links="https://danbooru.donmai.us/posts?tags=sky",
                             pages=1, mode=mode))


class Learning(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        p = patch.object(postcheck, "dbfile", Path(folder.name) / "local.sqlite")
        p.start()
        self.addCleanup(p.stop)

    def test_upgrade_existing_once(self):
        s = queue()
        del s["evaluation"]
        s.update(finished=True, held=42, metrics={
            "dan:adjusted": [1181, 1724, 1861], "dan:original": [1124, 1598, 1861]})
        with sqlite3.connect(postcheck.dbfile) as db:
            db.execute("CREATE TABLE lessons(post INTEGER PRIMARY KEY, digest TEXT UNIQUE, votes TEXT)")
            db.execute("INSERT INTO lessons VALUES(1,'a','{}')")
            db.execute("CREATE TABLE queue_state(id INTEGER PRIMARY KEY, data TEXT)")
            db.execute("INSERT INTO queue_state VALUES(1,?)", (json.dumps(s),))
        view = studio.action(dict(action="learningDashboard"))
        self.assertEqual(view["lifetime"], 1)
        self.assertTrue(view["runs"][0]["legacy"])
        self.assertEqual(view["runs"][0]["n"], 42)
        self.assertEqual(batch.dashboard(), view)
        postcheck.check(2, "b", {"sky": .31}, {"sky"}, True)
        postcheck.check(2, "b", {"sky": .31}, {"sky"}, True)
        postcheck.forget(2)
        self.assertEqual(batch.dashboard()["saved"], 1)
        self.assertEqual(batch.dashboard()["lifetime"], 2)

    def scan(self, start, n, truth, mode="learn"):
        ids = []
        i = start
        while len(ids) < n:
            if int(hashlib.sha256(str(i).encode()).hexdigest()[:8], 16) % 5 == 0:
                ids.append(i)
            i += 1
        s = queue(mode)
        s["todo"] = ids
        s["end"] = True
        with patch.object(batch, "retrieve", side_effect=lambda src, pid, auth:
                          (str(pid).encode(), truth)), patch.object(
                batch.tagger, "analyze_bytes", return_value={"raw": {"sky": .31, "sun": .31}}
        ), patch.object(batch, "vocabulary", return_value={"sky", "sun"}):
            while not s["finished"]:
                batch.step(s, {})
                s = batch.load()
        batch.action(studio, dict(action="batchArchive"))
        return batch.dashboard()

    def test_rollback_and_automatic_return(self):
        batch.load()
        scores = {"sun": .31, "sky": .31}
        for i in range(6):
            postcheck.check(i, "train"+str(i), scores, set(scores), True)
        self.assertFalse(self.scan(100, 19, {"sun"})["paused"])
        self.assertFalse(self.scan(500, 22, {"sun"}, "test")["paused"])
        data = self.scan(1000, 20, {"sun"})
        self.assertEqual(data["better"], [("sun", 20, 0)])
        self.assertEqual(data["worse"], [("sky", 0, 20)])
        self.assertEqual([r[0] for r in data["paused"]], ["sky"])
        self.assertEqual(data["saved"], 6)
        with postcheck.database() as db:
            after = postcheck.adjusted(db, scores)
            self.assertEqual(after["sky"], .31)
            self.assertGreater(after["sun"], .35)
            self.assertEqual(db.execute("SELECT count(*) FROM learning_samples").fetchone()[0], 0)
        data = self.scan(2000, 22, {"sun", "sky"})
        self.assertEqual(data["paused"], [])
        self.assertEqual([e[2] for e in data["events"]], ["Restored", "Paused"])
        self.assertEqual(len(data["runs"]), 4)
        with postcheck.database() as db:
            self.assertGreater(postcheck.adjusted(db, scores)["sky"], .35)

    def test_minimum_changes_and_mixed_evidence(self):
        batch.load()
        for i in range(6):
            postcheck.check(i, "train"+str(i), {"sky": .31}, {"sky"}, True)
        with postcheck.database() as db:
            for i in range(20):
                sample = {"sky": [.31, False]} if i < 7 else {}
                db.execute("INSERT INTO learning_samples VALUES(?,?)", (str(i), json.dumps(sample)))
            self.assertEqual(batch.review_tags(db, 1), [])
            db.execute("UPDATE learning_samples SET sample=? WHERE digest='8'",
                       (json.dumps({"sky": [.31, True]}),))
            self.assertEqual(batch.review_tags(db, 2), [])
        batch.action(studio, dict(action="batchClear"))
        with postcheck.database() as db:
            self.assertFalse(db.execute("SELECT * FROM learning_samples").fetchall())
