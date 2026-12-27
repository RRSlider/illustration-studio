from contextlib import ExitStack
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import postcheck
import studio


class UploadFeedback(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(postcheck, "dbfile", Path(temp.name) / "db"))
        stack.enter_context(patch.object(postcheck, "_uploads", {}))
        self.raw = {"sky": .34, "blue_eyes": .65, "sunlight": .12}

    def scan(self, image=b"first"):
        with patch("tagger.analyze", return_value=self.raw):
            return studio.action(dict(action="calibrated", pixels=base64.b64encode(image).decode()))

    def vote(self, result, tag, vote):
        return studio.action(dict(action="reviewUpload", digest=result["uploadDigest"], tag=tag, vote=vote))

    def test_repeat_flip_undo(self):
        first = self.scan()
        self.assertEqual(first["feedback"], {})
        for _ in range(2):
            self.assertEqual(self.vote(first, "sky", 1)["count"], 1)
        postcheck._uploads.clear()
        other = self.scan(b"second")
        self.assertEqual(other["feedback"], {})
        self.assertGreater(other["scores"]["sky"], .35)
        self.assertEqual(other["scores"]["blue_eyes"], .65)
        self.assertEqual(self.scan()["feedback"], {"sky": 1})
        self.vote(first, "sky", -1)
        self.assertLess(self.scan(b"second")["scores"]["sky"], .34)
        self.assertEqual(self.vote(first, "sky", 0)["count"], 0)
        self.assertEqual(self.scan()["scores"], self.raw)

    def test_opposing_votes_and_paused_tags(self):
        a, b = self.scan(), self.scan(b"second")
        self.vote(a, "sky", 1)
        self.vote(b, "sky", -1)
        self.assertEqual(self.scan()["scores"], self.raw)
        with postcheck.database() as db:
            db.execute("INSERT INTO paused_tags VALUES('sunlight',0,0,0)")
        self.assertTrue(self.vote(a, "sunlight", 1)["paused"])
        self.assertEqual(self.scan()["scores"], self.raw)

    def test_manual_feedback_isolated_from_post_evaluation(self):
        self.vote(self.scan(), "sky", 1)
        with postcheck.database() as db:
            self.assertEqual(postcheck.adjusted(db, self.raw), self.raw)
            self.assertEqual(db.execute("SELECT count(*) FROM lessons").fetchone()[0], 0)
        for tag, value in (("unknown", 1), ("sky", True), ("sky", 2)):
            with self.assertRaises(ValueError):
                self.vote(self.scan(), tag, value)
