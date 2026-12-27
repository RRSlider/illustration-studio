import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import batch, gallery_sources as g, studio, postcheck

LINK = "https://e-hentai.org/g/42/0123456789/"
TAGS = [
    "female:blond hair",
    "location:beach",
    "female:gloves",
    "artist:sky",
    "language:english",
    "other:unrecognized",
]
META = dict(count=2, tags=TAGS, title="Two pages")
PRED = dict(raw={"blonde_hair": 0.9, "beach": 0.52, "sky": 0.99}, preview="YQ==")


class Matching(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for m in [
            patch.object(postcheck, "dbfile", Path(folder.name) / "fixture.db"),
            patch.object(batch, "THUMBS", {}),
            patch.object(
                batch,
                "vocabulary",
                return_value={"blonde_hair", "beach", "gloves", "sky"},
            ),
            patch.object(batch.gallery, "lookup", return_value=META),
        ]:
            m.start()
            self.addCleanup(m.stop)
        batch.load()
        self.src = batch.page_info(batch.source(LINK))

    def call(self, op, **args):
        return studio.action(dict(action="page" + op, **args))

    def test_priority_queue_and_skip(self):
        with patch.object(batch, "vocabulary", return_value={"beach", "gloves", "blonde_hair"}):
            batch.page_record(self.src, 1, "one", dict(raw={"beach": .99, "gloves": .05}))
            batch.page_record(self.src, 2, "two", dict(raw={"beach": .50, "gloves": .35}))
            batch.page_record(self.src, 3, "three", dict(raw={"beach": .51, "gloves": .34}))
            self.call("Vote", gid=42, page=3, digest="three", label="location:beach", vote="yes")
            before = self.call("Export")
            q = self.call("List", filter="priority")
            self.assertEqual((q["total"], len(q["rows"])), (3, 1))
            first = q["rows"][0]
            self.assertEqual(first["page"], 2)
            self.assertEqual([m["tag"] for m in first["matches"][:2]], ["gloves", "beach"])
            self.assertEqual(first["matches"][1]["priorReviews"], 1)
            skipped = self.call("List", filter="priority", skip=[first["matches"][0]["reviewKey"]])
            self.assertEqual(skipped["remaining"], q["remaining"]-1)
            self.assertEqual(skipped["rows"][0]["matches"][0]["tag"], "beach")
            self.assertEqual(self.call("Export"), before)
            pending = self.call("Export", filter="priority")
            self.assertTrue(all(m["decision"] == "auto" and (m["score"] or 0) <= .9
                                for r in pending["rows"] for m in r["matches"]))
            self.assertEqual(self.call("List", filter="spot")["remaining"], 1)
            self.assertEqual(self.call("List", filter="priority", query="beach,gloves")["total"], 1)
            self.call("Vote", gid=42, page=2, digest="two", label="female:gloves", vote="no")
            self.assertEqual(self.call("List", filter="priority")["remaining"], q["remaining"]-1)
            self.assertEqual(self.call("List", filter="confirmed")["total"], 1)
            self.assertEqual(self.call("List", filter="rejected")["total"], 1)

    def test_no_guess_as_lesson(self):
        batch.page_record(self.src, 1, "a", PRED)
        row = self.call("List")["rows"][0]
        self.assertEqual(
            [x["state"] for x in row["matches"]], ["match", "review", "weak", "manual"]
        )
        self.assertIn("artist:sky", row["unsupported"])
        self.assertIsNone(row["matches"][2]["score"])
        self.assertEqual(
            self.call("List", query="blonde hair,beach", cut=50)["total"], 0
        )
        self.assertEqual(
            self.call("List", filter="positive", query="beach")["total"], 0
        )
        self.assertEqual(self.call("List", filter="review")["total"], 1)
        self.assertNotIn("preview", self.call("Export")["rows"][0])
        with postcheck.database() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM lessons").fetchone()[0], 0
            )

    def test_gallery_terms_respect_vocabulary_and_namespace(self):
        known = {"cow_girl", "cowgirl_position", "animal_ears", "hair_bun", "rabbit_ears"}
        self.assertEqual(batch.mapped_tag("female:cowgirl", known), "cow_girl")
        self.assertIsNone(batch.mapped_tag("female:cowgirl", {"cowgirl_position"}))
        self.assertIsNone(batch.mapped_tag("artist:cowgirl", known))
        self.assertEqual(batch.mapped_tag("male:Hair-Buns", known), "hair_bun")
        self.assertEqual(batch.mapped_tag("female:bunny girl", known), "rabbit_ears")

    def test_label_types_and_old_scores(self):
        import json, hashlib, base64
        digest = hashlib.sha256(b"page").hexdigest()
        labels = ["female:kemonomimi", "female:catgirl", "character:alice example",
                  "other:unknown outfit", "parody:Sample series", "other:ai generated"]
        self.src["labels"] = labels
        prediction = dict(raw={"animal_ears": .9, "cat_girl": .7}, characters={"example_alice": .84})
        with patch.object(batch, "vocabulary", return_value=set(prediction["raw"])), patch.object(
            batch, "character_tags", return_value={"example_alice"}
        ):
            batch.page_record(self.src, 1, digest, prediction)
            row = self.call("List")["rows"][0]
            self.assertEqual([m["tag"] for m in row["matches"]], ["animal_ears","example_alice","cat_girl",""])
            self.assertEqual(self.call("List", filter="metadata", query="sample series,ai generated")["total"], 1)
            self.assertEqual(self.call("List", filter="manual", query="unknown outfit", cut=80)["total"], 1)
            self.call("Learning", mode="review")
            for label in labels[2:4]:
                self.call("Vote", gid=42, page=1, digest=digest, label=label, vote="yes")
            with postcheck.database() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM gallery_signals").fetchone()[0], 0)
                legacy = dict(matches=[], unsupported=labels, lessons=10)
                db.execute("UPDATE page_library SET result=?", (json.dumps(legacy),))
            self.assertEqual(self.call("List", filter="confirmed")["total"], 1)
            self.call("Vote", gid=42, page=1, digest=digest, label=labels[0], vote="no")
            with patch.object(g, "public_page", return_value=dict(content=base64.b64encode(b"page"))), patch.object(
                batch.tagger, "analyze_bytes", return_value=prediction
            ):
                self.call("ScoreNew", gid=42, page=1, digest=digest)
            row = self.call("List")["rows"][0]
            self.assertEqual(row["matches"][0]["decision"], "no")
            self.assertEqual(row["matches"][0]["score"], .9)
            self.assertEqual(row["lessons"], 10)
            self.assertFalse(any(m.get("unscored") for m in row["matches"]))

    def test_bulk_scores_only_missing_across_galleries(self):
        import base64, hashlib, json
        from contextlib import ExitStack
        digest = hashlib.sha256(b"preview").hexdigest()
        with ExitStack() as stack:
            stack.enter_context(patch.object(g, "scan_index"))
            stack.enter_context(patch.object(batch, "character_tags", return_value={"demo"}))
            stack.enter_context(patch.object(batch.hardware, "hold", return_value=""))
            for gid in (42, 43, 44):
                batch.page_record(dict(self.src, gid=gid), 1, digest, PRED)
            self.call("Learning", mode="auto")
            self.call("Vote", gid=42, page=1, digest=digest, label="location:beach", vote="yes")
            with postcheck.database() as db:
                row = json.loads(db.execute("SELECT result FROM page_library WHERE gid=42").fetchone()[0])
                row.pop("labelVersion")
                row["unsupported"].append("female:gloves")
                row["matches"] = [m for m in row["matches"] if m["tag"] != "gloves"]
                db.execute("UPDATE page_library SET result=? WHERE gid IN (42,43)", (json.dumps(row),))
                prior = list(db.execute("SELECT * FROM gallery_signals"))
            self.assertEqual(self.call("LabelQueue", command="start")["total"], 2)
            self.call("LabelQueue", command="pause")
            self.assertFalse(batch.page_step(studio))
            self.call("LabelQueue", command="resume")
            ok = dict(content=base64.b64encode(b"preview"))
            fetch = stack.enter_context(patch.object(g, "public_page", side_effect=[
                g.GalleryConnectionError("timeout"), ok, dict(content=base64.b64encode(b"changed")), ok
            ]))
            analyze = stack.enter_context(patch.object(batch.tagger, "analyze_bytes",
                                                       return_value=dict(raw={"gloves": .99, "beach": .01})))
            self.assertTrue(batch.page_step(studio))
            self.assertTrue(self.call("State")["labels"]["paused"])
            self.call("LabelQueue", command="resume")
            self.assertTrue(batch.page_step(studio))
            self.assertTrue(batch.page_step(studio))
            self.assertFalse(batch.page_step(studio))
            state = self.call("State")["labels"]
            self.assertEqual((state["done"], state["failed"]), (1,1))
            self.assertEqual(analyze.call_count, 1)
            self.assertEqual(self.call("LabelQueue", command="start")["total"], 1)
            self.assertTrue(batch.page_step(studio))
            self.assertEqual(fetch.call_count, 4)
            self.assertEqual(self.call("LabelQueue", command="start")["total"], 0)
            current = self.call("List", gid=42)["rows"][0]
            tags = {m["tag"]:m for m in current["matches"]}
            self.assertEqual(tags["gloves"]["score"], .99)
            self.assertEqual(tags["beach"]["raw"], PRED["raw"]["beach"])
            self.assertEqual(tags["beach"]["decision"], "yes")
            with postcheck.database() as db:
                self.assertEqual(prior, list(db.execute("SELECT * FROM gallery_signals")))

    def test_corrections_and_votes(self):
        postcheck.check(2, "another", {"beach": 0.2}, {"beach"}, True)
        batch.page_record(self.src, 1, "a", PRED)
        self.assertGreater(
            next(
                x["score"]
                for x in self.call("List")["rows"][0]["matches"]
                if x["tag"] == "beach"
            ),
            0.52,
        )
        for n in (1, 2):
            batch.page_record(self.src, n, "a", PRED)
        args = dict(gid=42, page=1, digest="a", label="female:blond hair")
        self.call("Vote", **args, vote="no")
        batch.page_record(self.src, 1, "a", PRED)
        self.assertEqual(self.call("List", filter="rejected")["total"], 1)
        self.assertEqual(self.call("List", filter="match", query="blond")["total"], 1)
        self.call("Vote", **args, vote="yes")
        self.assertEqual(self.call("Export", filter="confirmed")["total"], 1)
        self.call("Vote", **args, vote="auto")
        self.assertEqual(self.call("List", filter="confirmed")["total"], 0)
        batch.page_record(self.src, 1, "b", PRED)
        with self.assertRaises(ValueError):
            self.call("Vote", **args, vote="yes")

    def test_preview_failure_recovery(self):
        self.call("Enqueue", link=LINK)
        failure = g.PreviewConnectionError("Preview server HTTPS connection failed.")
        with patch.object(batch.hardware, "hold", return_value=""), patch.object(
            g, "scan_index"
        ), patch.object(
            batch, "retrieve", side_effect=[(b"a", set()), failure, (b"b", set())]
        ) as fetch, patch.object(batch.tagger, "analyze_bytes", return_value=PRED):
            self.assertTrue(batch.page_step(studio))
            self.assertTrue(batch.page_step(studio))
            job = self.call("State")["jobs"][0]
            self.assertEqual((job["state"], job["skipped"], job["done"]), ("paused", 0, 1))
            self.assertIn("Resume at page 2", job["detail"])
            self.assertEqual(self.call("List")["total"], 1)
            self.call("Job", gid=42, command="queued")
            self.assertTrue(batch.page_step(studio))
            self.assertEqual(self.call("State")["jobs"][0]["state"], "complete")
            self.assertEqual([c.args[1] for c in fetch.call_args_list], [1, 2, 2])
            self.assertEqual(self.call("List")["total"], 2)

    def test_new_watch_match_and_resume(self):
        rule = g.watch_action(
            dict(
                action="watchAdd",
                words="Sample",
                depth=1,
                hours=1,
                mode="notify",
                images=1,
            )
        )["rules"][0]
        with patch.object(
            g,
            "search_titles",
            side_effect=[
                {1: ("https://e-hentai.org/g/1/0123456789/", "Sample")},
                {42: (LINK, "Sample two")},
            ],
        ):
            self.assertEqual(g.search_due(), 0)
            g.watch_action(dict(action="watchMode", id=rule["id"], mode="match"))
            g.watch_action(dict(action="watchNow", id=rule["id"]))
            self.assertEqual(g.search_due(), 1)
        g.dispatch_watch(studio)
        g.dispatch_watch(studio)
        self.assertEqual(len(self.call("State")["jobs"]), 1)
        self.call("Job", gid=42, command="paused")
        self.assertFalse(batch.page_step(studio))
        self.call("Job", gid=42, command="queued")
        with patch.object(batch.hardware, "hold", return_value=""), patch.object(
            g, "scan_index"
        ), patch.object(batch, "retrieve", return_value=(b"a", set())), patch.object(
            batch.tagger, "analyze_bytes", return_value=PRED
        ):
            self.assertTrue(batch.page_step(studio))
            self.assertTrue(batch.page_step(studio))
            self.assertFalse(batch.page_step(studio))
        self.assertEqual(self.call("State")["jobs"][0]["state"], "complete")
        self.assertEqual(self.call("List")["total"], 2)
        self.call("Job", command="remove", gid=42)
        self.assertEqual(self.call("State")["galleries"], [])

    def test_batch_duplicate_pixels_keep_each_page(self):
        s = batch.create(dict(links=LINK, pages=1, mode="dataset"))
        with patch.object(
            g, "scan_index", return_value=dict(numbers=[1, 2])
        ), patch.object(batch, "retrieve", return_value=(b"x", set())), patch.object(
            batch.tagger, "analyze_bytes", return_value=PRED
        ):
            while not s["finished"]:
                batch.step(s, {})
        self.assertEqual(self.call("List")["total"], 2)
        self.assertEqual(s["duplicates"], 1)
        self.assertIn("galleryMatches", s["recent"][0])
        batch.action(studio, dict(action="batchClear"))
        self.assertEqual(self.call("List")["total"], 2)
