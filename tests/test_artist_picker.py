import base64, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import postcheck as p, studio, batch

CDN = "https://cdn.donmai.us/"
PATH = "ab/cd/" + "1" * 32 + ".jpg"


class ArtistPicker(unittest.TestCase):
    def setUp(self):
        p.artist_rows.cache_clear()
        p.artist_thumb.cache_clear()
        p.known_artists.clear()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = patch.object(p, "dbfile", Path(tmp.name) / "test.sqlite")
        db.start()
        self.addCleanup(db.stop)

    def test_artist_only_and_preview(self):
        data = [
            dict(name="sky_lights", category=1, post_count=300, artist={"id": 9}),
            dict(name="sky_light", category=1, post_count=10, artist={"id": 8}),
            dict(name="sky_light_series", category=3, post_count=123),
            dict(
                name="sky_light_retired", category=1, post_count=90, is_deprecated=True
            ),
        ]
        with patch.object(p, "artist_api", return_value=data):
            rows = studio.action(dict(action="artistFind", query="Sky Light"))[
                "artists"
            ]
        self.assertEqual([r["name"] for r in rows], ["sky_light", "sky_lights"])
        self.assertEqual(batch.source(rows[0]["link"])["artist"], 8)
        url = CDN + "180x180/" + PATH
        item = dict(rating="g", tag_string_artist="sky_light", preview_file_url=url)
        jpg = b"\xff\xd8\xffJPEG"
        with patch.object(
            p,
            "artist_api",
            return_value=[
                item | dict(rating="s"),
                item | dict(is_banned=True),
                item | dict(preview_file_url="https://other.example/x"),
                item,
            ],
        ), patch.object(p, "read", return_value=jpg) as fetch:
            for _ in range(2):
                out = studio.action(dict(action="artistPreview", name="sky_light"))
                self.assertEqual(base64.b64decode(out["jpeg"]), jpg)
            fetch.assert_called_once_with(url, 400000)
        with self.assertRaises(ValueError):
            studio.action(dict(action="artistPreview", name="unsolicited"))

    def test_public_sample_and_skip_reasons(self):
        meta = dict(id=12, tag_string_general="beach sky", file_ext="jpg")
        sample = CDN + "sample/ab/cd/sample-" + "1" * 32 + ".jpg"
        for extra, reason in [
            ({}, "no public image"),
            ({"is_deleted": True}, "Deleted"),
            ({"file_url": "https://example.org/a.jpg"}, "analysis size"),
        ]:
            with patch.object(
                p, "read", return_value=json.dumps(meta | extra)
            ) as fetch:
                with self.assertRaisesRegex(p.SkipPost, reason):
                    p.load(12)
                self.assertEqual(fetch.call_count, 1)
        for extra in [{}, dict(file_url=CDN + "original/" + PATH, file_size=30000000)]:
            with patch.object(
                p,
                "read",
                side_effect=[
                    json.dumps(meta | extra | dict(large_file_url=sample)),
                    b"bytes",
                ],
            ) as fetch:
                self.assertEqual(p.load(12), (b"bytes", {"beach", "sky"}))
                self.assertEqual(fetch.call_args.args[0], sample)

    def test_archive_and_restart(self):
        batch.load()
        s = batch.create(
            dict(mode="test", pages=1, links="https://danbooru.donmai.us/posts/15")
        )
        batch.save(s)
        with self.assertRaises(ValueError):
            studio.action(dict(action="batchArchive"))
        s.update(finished=True, checked=1)
        batch.save(s)
        with p.database() as db:
            db.execute("INSERT INTO queue_results VALUES ('post','hash','{}')")
        p.check(9, "lesson", {"sky": 0.33}, {"sky"}, True)
        studio.action(dict(action="batchArchive"))
        self.assertIsNone(batch.load())
        a = studio.action(dict(action="batchArchives"))
        self.assertEqual(a["lessons"], 1)
        self.assertEqual(
            studio.action(dict(action="batchExport", archive=a["archives"][0]["id"])),
            [{}],
        )
        code = "import postcheck as p,sys;from pathlib import Path;p.dbfile=Path(sys.argv[1])\nwith p.database() as db: print(p.adjusted(db,{'sky':.33})['sky'])"
        score = subprocess.check_output(
            [sys.executable, "-c", code, str(p.dbfile)], text=True
        )
        self.assertGreater(float(score), 0.33)
