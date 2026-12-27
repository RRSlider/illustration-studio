import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import batch
import postcheck
import studio


class AutoGaps(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for mocked in (patch.object(postcheck, "dbfile", Path(temp.name) / "db"),
                       patch.object(batch, "worker", None),
                       patch.object(batch, "vocabulary", return_value={
                           "close-up","profile","upper_body","chibi","spot_color","shadow","sketch"})):
            mocked.start()
            self.addCleanup(mocked.stop)
        batch.load()
        self.state = batch.create(dict(links="https://danbooru.donmai.us/posts?tags=sky",
                                       mode="learn", pages=4))
        self.state.update(learned=1, checked=1, cycles=1, finished=True)
        batch.save(self.state)
        with batch.DB() as db:
            for n in range(12):
                db.execute("INSERT INTO gap_tests VALUES(?,?)", (str(n),json.dumps({"profile":True,"upper_body":False})))
            db.execute("INSERT INTO queue_results VALUES('dan:3','saved','{}')")

    def test_automatic_pass_once(self):
        with patch.object(batch.threading, "Thread") as thread:
            batch.automatic_followup(studio)
            thread.return_value.start.assert_called_once()
            s=batch.load()
            self.assertEqual(s["originalSources"],self.state["sources"])
            self.assertEqual(s["pages"],1)
            self.assertEqual([t["group"] for t in s["gaps"]["targets"]],["Framing","Style","Framing","Lighting"])
            self.assertEqual(s["sources"][0]["target"],"profile")
            self.assertTrue(all(src["tags"].endswith(" rating:g") for src in s["sources"]))
            with patch.object(batch,"listing",return_value=([3],False)):
                for _ in range(8):
                    batch.step(batch.load(),{})
            self.assertTrue(batch.load()["finished"])
            self.assertEqual(batch.load()["duplicates"],4)
            self.assertEqual(studio.action(dict(action="batchExport")),[{}])
            batch.worker=None
            batch.automatic_followup(studio)
            thread.return_value.start.assert_called_once()

    def test_respect_mode_pause_and_policy(self):
        with patch.object(batch.threading,"Thread") as thread:
            for change in ({"watch":True},{"mode":"test"},{"finished":False},{"learned":0}):
                batch.save(dict(self.state,**change))
                batch.automatic_followup(studio)
            batch.save(self.state)
            studio.action(dict(action="gapPolicy",enabled=False))
            self.assertFalse(batch.dashboard()["autoGaps"])
            batch.automatic_followup(studio)
            thread.assert_not_called()
            self.assertEqual(batch.load(),self.state)
