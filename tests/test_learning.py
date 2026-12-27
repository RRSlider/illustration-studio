from contextlib import closing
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
        with closing(sqlite3.connect(postcheck.dbfile)) as db, db:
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

    @patch.object(batch, "vocabulary", return_value={"anime_coloring", "candlelight", "lineart", "sunset"})
    def test_gap_planning_evidence_and_limits(self, vocab):
        postcheck.check(1, "abc", {"anime_coloring":.4, "lineart":.2}, {"anime_coloring"}, True)
        batch.load()
        with batch.DB() as db:
            db.execute("INSERT INTO gap_tests VALUES('check',?)", (json.dumps({"sunset":True}),))
        plan = studio.action(dict(action="gapPlan", size=4))
        self.assertEqual([t["tag"] for t in plan["targets"]], ["sunset","lineart","candlelight","anime_coloring"])
        self.assertEqual(plan["targets"][0]["misses"], 1)
        self.assertEqual(plan["targets"][-1]["positives"], 1)
        for invalid in [dict(size=0),dict(rounds=11),dict(group="custom")]:
            with self.assertRaises(ValueError):
                studio.action(dict(action="gapPlan", **invalid))
        self.assertIsNone(batch.load())

    @patch.object(batch, "vocabulary", return_value={"anime_coloring", "candlelight", "lineart", "sunset"})
    def test_gap_rounds_replan_resume_and_archive(self, vocab):
        batch.load()
        with batch.DB() as db:
            db.execute("INSERT INTO scan_preference VALUES(1,'character')")
            s = batch.gap_queue(db, dict(size=2, rounds=2))
        batch.save(s)
        with self.assertRaisesRegex(ValueError, "archive"):
            studio.action(dict(action="gapStart"))
        with patch.object(batch, "listing", side_effect=[([1],False),([2],False),([3],False),([11],False)]), \
             patch.object(batch, "retrieve", side_effect=lambda src,pid,auth:(str(pid).encode(),{src["target"]})), \
             patch.object(batch.tagger,"analyze_bytes",return_value={"raw":{"candlelight":.2, "anime_coloring":.3}}):
            for _ in range(8):
                s=batch.load()
                self.assertTrue(s["sources"][0]["tags"].endswith(" rating:g"))
                batch.step(s,{})
        self.assertEqual(s["gapHistory"], [["candlelight","anime_coloring"],["sunset","lineart"]])
        self.assertEqual(s["checked"],4)
        self.assertEqual(s["learned"]+s["held"],4)
        self.assertGreater(s["held"],0)
        self.assertEqual(sum(t["held"] for t in s["gapResults"].values()),s["held"])
        self.assertTrue(s["finished"])
        self.assertEqual(studio.action(dict(action="batchArchive"))["preferred"], "character")
        self.assertEqual(studio.action(dict(action="batchState"))["preferred"], "character")
        plan=studio.action(dict(action="gapPlan"))
        self.assertTrue(all(t["page"]==2 for t in plan["targets"]))
        self.assertEqual(sum(t["tests"] for t in plan["targets"]),s["held"])

    def test_gap_verifies_rating_and_target_before_image(self):
        for rate, tags in [("g","sky"),("s","candlelight")]:
            with patch.object(postcheck,"read",return_value=json.dumps(
                    dict(id=12,rating=rate,tag_string_general=tags))) as read:
                with self.assertRaises(postcheck.SkipPost):
                    postcheck.load(12, general_target="candlelight")
                read.assert_called_once()

    def test_visual_metadata_and_rating(self):
        post = dict(id=43, rating="g", tag_string_general="sky",
                    tag_string_meta="watercolor_(medium) traditional_media highres absurdres",
                    file_url="https://cdn.donmai.us/original/aa/aa/"+"a"*32+".jpg")
        with patch.object(postcheck, "read", side_effect=[json.dumps(post), b"image"]):
            _, tags = postcheck.load(43, general_target="watercolor_(medium)")
        self.assertEqual(tags, {"sky", "watercolor_(medium)", "traditional_media"})
        self.assertIn("highres", tags.metadata)
        with patch.object(postcheck, "read", return_value=json.dumps(dict(post, rating="s"))):
            with self.assertRaises(postcheck.SkipPost):
                postcheck.load(43, general_target="traditional_media")
        with patch.object(postcheck, "load", return_value=(b"test", tags)), \
             patch.object(batch.tagger, "analyze_bytes", return_value=dict(
                 raw={"traditional_media":.3}, preview="test")):
            r = postcheck.run(dict(url="https://danbooru.donmai.us/posts/43", learn=True))
        self.assertEqual(set(r["visualMeta"]),tags-{"sky"})
        self.assertEqual(r["otherMeta"], ["absurdres", "highres"])
        self.assertNotIn("highres", r["truth"])

    def test_visual_adjustments_require_positive_support(self):
        raw={"backlighting":.12, "shadow":.12, "sky":.12}
        for i in range(1,9):
            labels={"backlighting","sky"}
            if i%2: labels.add("shadow")
            postcheck.check(i,str(i),raw,labels,True)
        with batch.DB() as db:
            scores=postcheck.adjusted(db,raw)
            self.assertGreaterEqual(scores["backlighting"],.35)
            self.assertLess(scores["sky"],.35)
            self.assertLess(scores["shadow"],.35)
            db.execute("INSERT INTO paused_tags VALUES('backlighting', 1, 0, 8)")
            self.assertEqual(postcheck.adjusted(db,raw)["backlighting"],.12)

    def test_visual_detail_does_not_override_subject_or_invent_tags(self):
        names = ["candle", "candlelight", "lineart", "smile", "night"]
        rows=[{"name":n,"category":"0"} for n in names]
        cues=dict(dark=.4,warmth=.2,rim=.1,edges=.1,contrast=.2,color=.04)
        result=batch.tagger.visual_scores(rows,[.9,.04,.4,.01,0],[.9,.2,.2,.99,.01],cues)
        self.assertNotIn("smile",result)
        self.assertNotIn("night",result)
        self.assertGreater(result["candlelight"],.05)
        self.assertGreaterEqual(result["lineart"],.4)
