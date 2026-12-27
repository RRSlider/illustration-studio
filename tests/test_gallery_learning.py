from contextlib import ExitStack
import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import batch
import postcheck as pc
import studio


class GalleryLearning(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(pc, "dbfile", Path(tmp.name)/"learning.db"))
        stack.enter_context(patch.object(pc, "_uploads", {}))
        stack.enter_context(patch.object(batch, "vocabulary", return_value={"sky","rain"}))
        stack.enter_context(patch.object(batch, "THUMBS", {}))
        batch.load()
        self.src = dict(gid=12, title="Test", url="fixture", labels=["location:sky","other:rain","artist:sky"])

    def mode(self, mode):
        return studio.action(dict(action="pageLearning",mode=mode))

    def status(self):
        return studio.action(dict(action="pageState"))["learning"]

    def page(self, n, score=.96, digest=None):
        return batch.page_record(self.src,n,digest or str(n),dict(raw={"sky":score,"rain":.94}))[0]

    def vote(self, n, vote):
        return studio.action(dict(action="pageVote",gid=12,page=n,digest=str(n),label="location:sky",vote=vote))

    def sample(self, truth, score=.345):
        with pc.database() as db:
            for i in range(20):
                db.execute("INSERT OR REPLACE INTO gallery_checks VALUES(?,?)",
                           ("sample"+str(i),json.dumps({"sky":[score,truth]})))
            batch.finish_evaluation(db, {"mode":"test"})

    def test_review_mode_reversible(self):
        self.page(1,.3)
        self.vote(1,"yes")
        self.assertFalse(self.status()["shifts"])
        self.assertGreater(self.mode("review")["shifts"]["sky"],0)
        self.vote(1,"no")
        self.assertLess(self.status()["shifts"]["sky"],0)
        self.vote(1,"auto")
        self.assertFalse(self.status()["shifts"])
        self.vote(1,"yes")
        self.page(1,.3,"different")
        self.assertFalse(self.status()["shifts"])
        self.assertFalse(self.mode("off")["shifts"])

    def test_auto_pending_dedup_and_rollback(self):
        self.mode("auto")
        for i in range(1,4):
            self.page(i)
        self.page(4,digest="1")
        self.assertEqual(self.status()["automatic"],3)
        self.assertEqual(self.status()["pending"],["sky"])
        self.assertFalse(self.status()["shifts"])
        self.sample(True)
        self.assertGreater(self.status()["shifts"]["sky"],0)
        with pc.database() as db:
            self.assertGreater(pc.upload_scores(db,"",{"sky":.345})["scores"]["sky"],.35)
            self.assertEqual(pc.adjusted(db,{"sky":.345})["sky"],.345)
        self.sample(False)
        state=self.status()
        self.assertNotIn("sky",state["shifts"])
        self.assertEqual(state["blocked"]["sky"]["losses"],20)
        with pc.database() as db:
            self.assertEqual(pc.upload_scores(db,"",{"sky":.345})["scores"]["sky"],.345)
            self.assertEqual(db.execute("SELECT count(*) FROM lessons").fetchone()[0],0)
        self.assertIn("sky",studio.action(dict(action="learningDashboard"))["galleryLearning"]["blocked"])

    def test_manual_wins_and_remove(self):
        self.mode("auto")
        self.sample(False,.36)
        for i in range(1,5):
            self.page(i)
        self.vote(1,"no")
        self.assertLess(self.status()["shifts"]["sky"],0)
        self.assertEqual(self.status()["reviewed"],1)
        self.assertEqual(self.status()["automatic"],3)
        studio.action(dict(action="pageJob",command="remove",gid=12))
        self.assertFalse(self.status()["shifts"])

    def test_exclude_contaminated_and_check_probability_error(self):
        self.mode("auto")
        self.sample(False,.21)
        for i in range(1,4):
            self.page(i)
        self.assertEqual(self.status()["blocked"]["sky"]["losses"],0)
        self.page(4,digest="sample1")
        self.assertEqual(self.status()["checks"],19)
        self.assertFalse(self.status()["shifts"])

    def test_visual_memory_and_forget(self):
        def scan(i,tags):
            pixels=base64.b64encode(bytes([20+i,45,70,255])*448**2)
            with pc.database() as db:
                return pc.upload_scores(db,pixels,tags)
        def label(r,v):
            return studio.action(dict(action="reviewUpload",digest=r["uploadDigest"],missing=True,tag="custom_halo",vote=v))
        first=scan(0,{"sky":.93})
        label(first,1)
        self.assertFalse(scan(0,{"sky":.93})["memory"])
        pc._uploads.clear()
        second=scan(1,{"sky":.93})
        self.assertEqual(second["memory"][0]["tag"],"custom_halo")
        self.assertNotIn("custom_halo", second["scores"])
        label(second,-1)
        self.assertFalse(scan(2,{"sky":.93})["memory"])
        label(second,0)
        label(scan(0,{"sky":.93}),0)
        with pc.database() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM visual_examples").fetchone()[0],0)
        self.assertFalse(scan(2,{"sky":.93})["memory"])
