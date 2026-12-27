import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import postcheck as pc
import studio


class DanbooruComparisons(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = patch.object(pc, "dbfile", Path(tmp.name) / "test.sqlite")
        db.start()
        self.addCleanup(db.stop)
        self.raw = dict(portrait=.7, sunlight=.8, anime_coloring=.55, night=.15, blue_hair=.9)
        self.measured = dict(dark=.1, rim=.03, warmth=.04, contrast=.23, color=.2, edges=.15)

    def test_legacy_positives_only_and_no_upload(self):
        for i in range(1, 6):
            pc.check(i, str(i), self.raw, {"portrait","sunlight","anime_coloring"}, True)
        pc.check(8, "holdout", self.raw, set(self.raw), False)
        with pc.database() as db:
            db.execute("DELETE FROM dan_looks")
            before=list(db.execute("SELECT * FROM lessons"))
        payload = dict(action="calibrated", pixels=base64.b64encode(b"reference").decode(),
                       characters=True, compareLooks=True, sourceDigest="1")
        with patch.object(pc.client,"open",side_effect=AssertionError("network access")), patch(
            "tagger.analyze", return_value=dict(raw=self.raw,characters={},visualFeatures=self.measured)
        ):
            result = studio.action(payload)
            plain = studio.action(dict(payload,compareLooks=False))
        self.assertEqual(result["scores"],plain["scores"])
        self.assertNotIn("danLooks",plain)
        self.assertEqual(result["danLooks"]["examples"],4)
        for group, tag in [("Framing","portrait"),("Lighting","sunlight"),("Rendering","anime_coloring")]:
            matches = result["danLooks"]["groups"][group]["options"]
            self.assertEqual([m["tag"] for m in matches],[tag])
            self.assertEqual(set(matches[0]["posts"]),{2,3,4,5})
            self.assertTrue(matches[0]["suggest"])
        with pc.database() as db:
            self.assertEqual(list(db.execute("SELECT * FROM lessons")),before)
            self.assertEqual(db.execute("SELECT count(*) FROM upload_feedback").fetchone()[0],0)

    def test_missing_scores_measurements_and_forget(self):
        for i in (1,2,3):
            pc.check(i, str(i), {"sky":.7}, {"lineart","shadow","monochrome"}, True, measurements=self.measured)
        with pc.database() as db:
            found=pc.danbooru_looks(db,{},self.measured)["groups"]
            self.assertEqual(found["Framing"]["neighbors"],0)
            self.assertEqual([m["tag"] for m in found["Rendering"]["options"]],["lineart"])
            self.assertTrue(found["Lighting"]["options"][0]["suggest"])
            self.assertEqual(pc.danbooru_looks(db,{})["groups"]["Lighting"]["neighbors"],0)
            db.execute("INSERT INTO paused_tags VALUES('lineart',0,0,0)")
        pc.forget(1)
        with pc.database() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM dan_looks").fetchone()[0],2)
            found=pc.danbooru_looks(db,{},self.measured)["groups"]
            self.assertFalse(found["Lighting"]["options"][0]["suggest"])
            self.assertEqual(found["Rendering"]["options"],[])
