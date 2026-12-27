from contextlib import ExitStack
import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import batch
import postcheck


class VisualTraining(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(postcheck, "dbfile", Path(temp.name) / "db"))
        stack.enter_context(patch.object(postcheck, "_uploads", {}))
        with postcheck.database() as db:
            batch.init(db)
            for i in range(160):
                votes = {"sunlight": .8 if i%2 else -.07, "sky": .05 if i%2 else -.035}
                db.execute("INSERT INTO lessons VALUES(?,?,?)", (i+1, str(i), json.dumps(votes)))
            db.execute("INSERT INTO upload_feedback VALUES('private','sky',1)")

    def test_defer_and_refresh(self):
        with postcheck.database() as db:
            db.execute("INSERT INTO queue_state VALUES(1,?)", (json.dumps(dict(finished=False,evaluation={})),))
        batch.refresh_after_learning()
        with postcheck.database() as db:
            self.assertFalse(postcheck.visual_model(db))
            db.execute("UPDATE queue_state SET data=?", (json.dumps(dict(finished=True,evaluation={})),))
        batch.refresh_after_learning()
        with patch.object(postcheck, "train_visual", side_effect=AssertionError):
            batch.refresh_after_learning()
        with postcheck.database() as db:
            model = postcheck.visual_model(db)
            self.assertEqual(model["count"], 160)
            self.assertTrue(model["groups"]["Lighting"]["enabled"])
            self.assertFalse(model["groups"]["Style"]["enabled"])
            self.assertEqual(db.execute("SELECT * FROM upload_feedback").fetchall(), [("private","sky",1)])
            def scan(sky):
                raw = {"sky": sky, "sunlight": .2}
                result = postcheck.upload_scores(db, base64.b64encode(b"test"), raw)
                self.assertEqual(raw["sunlight"], .2)
                return result["scores"]["sunlight"]
            self.assertGreater(scan(.95), scan(.1))
            db.execute("INSERT INTO paused_tags VALUES('sunlight',0,0,0)")
            self.assertEqual(scan(.95), .2)
        self.assertEqual(postcheck.forget(1), 159)
        with postcheck.database() as db:
            self.assertFalse(postcheck.visual_model(db))
        batch.refresh_after_learning()
        with postcheck.database() as db:
            self.assertEqual(postcheck.visual_model(db)["count"], 159)
