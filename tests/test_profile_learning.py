"""Character profile fixtures use no remote service or personal storage."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import batch
import postcheck as pc
import studio


def options(name="hero_(series)", **kwargs):
    return dict(dict(links="", pages=1, mode="character", character=name), **kwargs)


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = patch.object(pc, "dbfile", Path(tmp.name) / "test.sqlite")
        p.start()
        self.addCleanup(p.stop)
        batch.load()

    def test_search_and_labels(self):
        with patch.object(pc, "artist_api", return_value=[
            dict(name="hero", category=4, post_count=42),
            dict(name="hero2", category=1, post_count=19),
        ]) as get:
            self.assertEqual(studio.action(dict(action="characterFind", query="her")),
                             [dict(name="hero", count=42)])
            self.assertEqual(get.call_args.args[1]["search[category]"], 4)
        self.assertEqual(batch.create(options())["sources"][0]["tags"], "hero_(series) solo")
        for d in [options(""), options("tag*"), options(links="https://danbooru.donmai.us/posts?tags=wrong"),
                  options(links="https://e-hentai.org/g/123/0123456789/")]:
            with self.assertRaises(ValueError):
                batch.create(d)
        for tags, names in [("solo", "other"), ("solo", "hero other"), ("landscape", "hero")]:
            meta = dict(id=1, tag_string_character=names, tag_string_general=tags)
            with patch.object(pc, "read", return_value=json.dumps(meta)) as fetch:
                with self.assertRaises(pc.SkipPost):
                    pc.load(1, "hero")
                self.assertEqual(fetch.call_count, 1)

        meta = dict(id=1, tag_string_character="hero winter_hero", tag_string_general="solo",
                    file_url="https://cdn.donmai.us/original/aa/aa/"+("a"*32)+".jpg")
        with patch.object(pc, "read", side_effect=[json.dumps(meta), b"pic"]):
            self.assertEqual(pc.load(1, "hero", "winter_hero"), (b"pic", {"solo"}, "jpg"))

    def scan(self, start=1, name="hero", trait="hood", look="Default"):
        s = batch.create(options(name, look=look))
        s.update(todo=list(range(start, start+30)), end=True)
        raw = {trait: .9, "extra": .9}
        with patch.object(pc, "load", side_effect=lambda pid, n: (
                str(pid).encode(), {"solo", trait}, "jpg")), patch.object(
                batch.tagger, "analyze_bytes", return_value=dict(
                    raw=raw, profile={"tags": raw, "face": {trait: 7}})):
            while not s["finished"]:
                batch.step(s, {})
                s = batch.load()
        studio.action(dict(action="batchArchive"))
        return s

    def test_profile_recognition_and_dataset(self):
        s = self.scan()
        self.assertGreater(s["held"], 0)
        self.assertGreater(s["learned"], 0)
        self.assertEqual(studio.action(dict(action="batchState"))["preferred"], "character")
        self.assertEqual(self.scan()["duplicates"], 30)
        self.scan(100, look="Winter", trait="scarf")
        self.scan(200, name="other", trait="ponytail")
        dash = batch.dashboard()
        self.assertEqual(dash["saved"], 0)
        self.assertFalse(dash["runs"])
        hero = dash["profiles"][0]
        self.assertEqual(hero["train"] + hero["held"], 60)
        self.assertEqual(hero["lookHits"], hero["tested"])
        self.assertEqual(hero["wrong"], 0)
        with patch.object(batch.tagger,
                          "analyze", return_value=dict(
                              raw={}, characters={}, profile={"tags": {"scarf": .9}, "face": {"scarf": 4}})):
            result = studio.action(dict(action="calibrated", pixels="", characters=True))
        self.assertEqual(result["learned"][0]["name"], "hero")
        self.assertEqual(result["learned"][0]["look"], "Winter")
        manifest = studio.action(dict(action="characterManifest", name="hero", look="Default"))
        self.assertEqual(len(manifest), 30)
        self.assertEqual(sum(i["role"]=="holdout" for i in manifest), s["held"])
        self.assertEqual(manifest[0]["caption"], "hood")
        with patch.object(pc, "load", return_value=(b"1", {"solo"}, "jpg")):
            self.assertEqual(studio.action(dict(action="characterFile", name="hero", post=1))["ext"], "jpg")
            with self.assertRaises(pc.SkipPost):
                studio.action(dict(action="characterFile", name="hero", post=2))
        studio.action(dict(action="characterForget", name="hero"))
        self.assertEqual([x["name"] for x in batch.dashboard()["profiles"]], ["other"])

    def test_holdout_does_not_enter_model(self):
        with pc.database() as db:
            for i in range(4):
                feat = {"tags": {"secret" if i==3 else "hood": 1}}
                db.execute("INSERT INTO character_examples VALUES(?,?,?,?,?,?,?,?)",
                           (i,str(i),"hero","A",int(i==3),json.dumps(feat),"","jpg"))
            pc.rebuild_profiles(db,"hero")
            self.assertNotIn("secret", pc.models(db)["hero"]["A"]["tags"])
            self.assertEqual(pc.profile_list(db)[0]["hits"], 0)

    def test_previous_learning_mode(self):
        s = batch.create(options(links="https://danbooru.donmai.us/posts/1", mode="learn"))
        s["finished"] = True
        batch.save(s)
        studio.action(dict(action="batchArchive"))
        self.assertEqual(studio.action(dict(action="batchState"))["preferred"], "learn")
