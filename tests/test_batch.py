import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import batch, postcheck, studio

SEARCH = "https://danbooru.donmai.us/posts?tags=landscape&page=3"
RULE = "https://rule34.xxx/index.php?page=post&s=list&tags=landscape&pid=42"
EH = "https://e-hentai.org/g/123/0123456789/"


class Batch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = patch.object(postcheck, "dbfile", Path(tmp.name) / "test.sqlite")
        patcher.start()
        self.addCleanup(patcher.stop)
        batch.load()

    def test_parsing(self):
        self.assertEqual(batch.source(SEARCH)["start"], 3)
        self.assertEqual(batch.source(RULE)["offset"], 42)
        self.assertEqual(batch.source(EH + "?p=2")["start"], 3)
        for bad in (
            RULE + "&api_key=hidden",
            SEARCH.replace("us", "us.invalid"),
            "http://localhost/",
            EH + "x",
        ):
            with self.assertRaises(ValueError):
                batch.source(bad)
        with self.assertRaises(ValueError):
            batch.create(dict(links=RULE, pages=2, mode="learn"))
        with self.assertRaises(ValueError):
            batch.credentials(batch.create(dict(links=RULE, pages=2, mode="test")), {})

    def test_artist_search(self):
        src = batch.source("https://danbooru.donmai.us/artists/123")
        with patch.object(
            batch.gallery, "fetch", side_effect=[{"name": "abc"}, [{"id": 42}], []]
        ) as get:
            self.assertEqual(batch.listing(src, 1, {}), ([42], False))
            self.assertEqual(batch.listing(src, 2, {}), ([], True))
            self.assertIn("tags=abc&page=2", get.call_args.args[0])

    def test_all_danbooru_resume_overlap_and_duplicate_bytes(self):
        s = batch.create(dict(links=SEARCH, pages=1, mode="study", allDanbooru=True))
        self.assertEqual(s["sources"][0]["start"], 1)
        self.addCleanup(batch.stop.clear)
        batch.stop.clear()
        def fetch_post(src, pid, auth):
            if pid == 6:
                batch.stop.set()
            return (b"same" if pid in (5,4) else bytes([pid])), set()
        with patch.object(batch.gallery, "fetch", side_effect=[
            [{"id":6},{"id":5}], [{"id":5},{"id":4},{"id":3}], []
        ]) as get, patch.object(batch, "retrieve", side_effect=fetch_post) as read, patch.object(
            batch.tagger, "analyze_bytes", return_value={"raw":{"sky":.8}}
        ) as predict, patch.object(batch.hardware, "hold", return_value=""), patch.object(batch.stop, "wait"):
            batch.run(studio, s, {})
            saved = batch.load()
            self.assertEqual(saved["todo"], [5])
            self.assertEqual(saved["sources"][0]["before"], 5)
            self.assertFalse(saved["finished"])
            batch.stop.clear()
            batch.run(studio, saved, {})
            done = batch.load()
            self.assertTrue(done["finished"])
            self.assertEqual((done["checked"],done["duplicates"]), (3,2))
            self.assertEqual([c.args[1] for c in read.call_args_list], [6,5,4,3])
            self.assertEqual(predict.call_count, 3)
            self.assertEqual([c.args[0].split("page=")[1].split("&")[0] for c in get.call_args_list], ["1","b5","b3"])

    def test_all_danbooru_watch_and_limits(self):
        single = "https://danbooru.donmai.us/posts/22"
        s = batch.create(dict(links="\n".join([SEARCH, RULE, EH, single]), pages=3, mode="study",
                              allDanbooru=True, allGallery=False))
        self.assertEqual([bool(x.get("allDanbooru")) for x in s["sources"]], [True,False,False,False])
        self.assertEqual(batch.listing(s["sources"][-1], 1, {}), ([22], True))
        s = batch.create(dict(links="https://danbooru.donmai.us/artists/123", pages=1,
                              mode="study", allDanbooru=True, watch=True))
        rows = [[{"id":i}] for i in range(101,0,-1)]
        with patch.object(batch.gallery, "fetch", side_effect=[{"name":"abc"}, *rows, [], []]) as get, patch.object(
            batch, "process"
        ) as process:
            for _ in range(203):
                batch.step(s,{})
            self.assertEqual(process.call_count, 101)
            self.assertEqual(s["cycles"],1)
            self.assertNotIn("before",s["sources"][0])
            batch.step(s,{})
            self.assertIn("page=1&",get.call_args.args[0])

    def test_all_danbooru_repeated_page_guard(self):
        src = batch.create(dict(links=SEARCH, pages=2, mode="test", allDanbooru=True))["sources"][0]
        with patch.object(batch.gallery, "fetch", return_value=[{"id":42}]):
            batch.listing(src,1,{})
            with self.assertRaisesRegex(ValueError, "repeated"):
                batch.listing(src,2,{})
            self.assertEqual(src["before"],42)

    def test_two_pages_resume(self):
        s = batch.create(dict(links=SEARCH + "\n" + SEARCH, pages=2, mode="test"))
        with patch.object(
            batch, "listing", side_effect=[([1, 2], False), ([2, 3], False)]
        ) as listing, patch.object(
            batch,
            "retrieve",
            side_effect=[(b"a", {"sky"}), (b"b", {"sky"}), (b"b", {"sky"})],
        ), patch.object(
            batch.tagger, "analyze_bytes", return_value={"raw": {"sky": 0.8}}
        ), patch.object(
            batch, "vocabulary", return_value={"sky"}
        ):
            while not s["finished"]:
                batch.step(s, {})
                s = batch.load()
        self.assertEqual([x.args[1] for x in listing.call_args_list], [3, 4])
        self.assertEqual((s["checked"], s["duplicates"]), (2, 2))
        self.assertEqual(s["metrics"]["dan:original"], [2, 2, 2])
        self.assertEqual(len(batch.action(studio, dict(action="batchExport"))), 2)
        batch.action(studio, dict(action="batchClear"))
        self.assertIsNone(batch.load())
        with postcheck.database() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM lessons").fetchone()[0], 0
            )

    def test_project_study_archive_and_reuse(self):
        import projects
        pid, other = "a"*32, "b"*32
        with tempfile.TemporaryDirectory() as folder, patch.object(
            projects, "root", Path(folder)
        ), patch.object(studio, "desktop_mode", True), patch.object(
            batch, "listing", return_value=([1, 2], True)
        ), patch.object(batch, "retrieve", side_effect=[(b"a", set()), (b"b", set())]), patch.object(
            batch.tagger, "analyze_bytes",
            return_value={"raw": {"sky": .9, "lineart": .8, "candlelight": .6, "sketch": .1}}
        ):
            for owner in (pid, other):
                projects.dispatch("save/"+owner+"/0", b'{"version":1,"title":"Test","assets":[]}')
            def stats(owner):
                return projects.dispatch("artist/"+owner+"/0", b"")
            s = batch.create(dict(links=SEARCH, pages=1, mode="study"))
            s.update(artistProject=pid, artistScan="d"*32)
            while not s["finished"]:
                self.assertEqual(stats(pid)["images"], 0)
                batch.step(s, {})
                s = batch.load()
            expected = dict(images=2, scans=1, counts=dict(lineart=2, candlelight=2))
            self.assertEqual(stats(pid), expected)
            self.assertEqual(stats(other)["images"], 0)
            batch.action(studio, dict(action="batchArchive"))
            for owner in (pid, other, other):
                batch.action(studio, dict(action="artistImport", project=owner, archive=1))
                self.assertEqual(stats(owner), expected)
            projects.dispatch("forgetArtist/"+pid+"/1", b"")
            self.assertEqual(stats(pid)["images"], 0)
            self.assertEqual(stats(other), expected)
            projects.dispatch("delete/"+other+"/1", b"")
            self.assertEqual(stats(other)["images"], 0)

    def test_gallery_not_labels(self):
        s = batch.create(dict(links=EH, mode="study", pages=1))
        self.assertTrue(s["sources"][0]["allGallery"])
        limited = batch.create(dict(links=EH, mode="study", pages=1, allGallery=False))
        self.assertFalse(limited["sources"][0].get("allGallery"))
        with patch.object(
            batch.gallery, "lookup", return_value=dict(count=21, tags=["wrong"])
        ), patch.object(
            batch.gallery,
            "scan_index",
            side_effect=[dict(numbers=[1]), dict(numbers=[21])],
        ), patch.object(
            batch.gallery,
            "public_page",
            side_effect=[dict(content="YQ=="), dict(content="Yg==")],
        ), patch.object(
            batch.tagger, "analyze_bytes", return_value={"raw": {"sky": 0.9}}
        ):
            while not s["finished"]:
                batch.step(s, {})
        self.assertEqual(s["top"], {"sky": 2})
        self.assertFalse(s["metrics"])

    def test_rule_paging(self):
        with patch.object(
            batch,
            "r34",
            side_effect=lambda p, a: [
                dict(id=p["pid"] * 20 + i + 1) for i in range(20)
            ],
        ):
            self.assertEqual(
                batch.listing(batch.source(RULE), 1, {})[0], list(range(43, 63))
            )
            self.assertEqual(
                batch.listing(batch.source(RULE), 2, {})[0], list(range(63, 83))
            )

    def test_holdout(self):
        s = batch.create(dict(links=SEARCH, mode="learn", pages=1))
        with patch.object(
            batch,
            "retrieve",
            side_effect=lambda src, pid, auth: (str(pid).encode(), {"sky"}),
        ), patch.object(
            batch.tagger, "analyze_bytes", return_value={"raw": {"sky": 0.8}}
        ), patch.object(
            batch, "vocabulary", return_value={"sky"}
        ):
            for pid in range(1, 31):
                batch.process(s, s["sources"][0], pid, {})
        self.assertGreater(s["held"], 0)
        self.assertGreater(s["learned"], 0)
        self.assertEqual(s["learned"] + s["held"], 30)
        self.assertEqual(s["metrics"]["dan:original"][2], s["held"])
