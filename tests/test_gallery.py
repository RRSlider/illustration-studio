from pathlib import Path
import unittest, sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gallery_sources as g


class GalleryTests(unittest.TestCase):
    def test_preview_network_errors(self):
        import ssl
        url = "https://example.com/private"
        with patch.dict(g.last, {}, clear=True), patch.object(g.time, "sleep"), patch.object(
            g.client, "open", side_effect=[
                g.error.URLError(ssl.SSLError("wrong version")),
                g.error.URLError(ssl.SSLCertVerificationError("certificate")),
                TimeoutError(), g.error.HTTPError(url, 429, "", {}, None),
            ]
        ):
            with self.assertRaisesRegex(g.PreviewConnectionError, "HTTPS"):
                g.fetch(url, image=True)
            for text, image in [("certificate", True), ("timed out", False), ("429", True)]:
                with self.assertRaisesRegex(ValueError, text) as caught:
                    g.fetch(url, image=image)
                self.assertNotIsInstance(caught.exception, g.PreviewConnectionError)
                self.assertNotIn("private", str(caught.exception))

    def test_api_scope(self):
        entry = dict(
            id=12,
            title={"english": "Test"},
            tags=[dict(type="artist", name="demo")],
            num_pages=1,
            pages=[dict(number=1, path="/galleries/12/1.jpg", width=100, height=100)],
        )
        with patch.object(g, "fetch", side_effect=[entry, b"example"]) as call:
            item = g.action(
                dict(
                    action="gallerySource",
                    url="https://nhentai.net/g/12/",
                    apiKey="test-only",
                )
            )
            self.assertEqual(call.call_args.kwargs, {"key": "test-only"})
            self.assertNotIn("test-only", str(item))
            g.action(dict(action="galleryPage", handle=item["pages"][0]["handle"]))
            self.assertEqual(call.call_args.kwargs, {"image": True})
            self.assertEqual(
                call.call_args.args[0], "https://i1.nhentai.net/galleries/12/1.jpg"
            )

    def test_metadata(self):
        with patch.object(
            g,
            "fetch",
            return_value={"gmetadata": [dict(gid=22, title="Example", filecount="4")]},
        ) as call:
            r = g.lookup("https://e-hentai.org/g/22/abcdef1234/", "test-only")
            self.assertNotIn("test-only", str(call.call_args))
            self.assertEqual(r["pages"], [])
            self.assertEqual(r["count"], 4)

    def test_input(self):
        with patch.object(g, "fetch") as read:
            for bad in [
                "https://example.com/g/22/",
                "https://nhentai.net.evil.example/g/22/",
                "http://nhentai.net/g/22/",
            ]:
                with self.assertRaises(ValueError):
                    g.lookup(bad, "test-only")
            read.assert_not_called()

    def test_public_pages(self):
        url = "https://e-hentai.org/g/22/abcdef1234/"
        listing = '<a href="https://e-hentai.org/s/abcdef1234/22-21">a</a><a href="https://e-hentai.org/s/abcdef1234/23-22">b</a>'
        image = '<img id="img" src="https://a.b.hath.network:8990/h/path/21.jpg">'
        with patch.dict(g.indexes, {}, clear=True), patch.object(
            g, "fetch", side_effect=[listing, image, b"\xff\xd8\xfftest"]
        ) as read:
            a = dict(action="galleryIndex", url=url, index=1)
            self.assertEqual(g.action(a)["numbers"], [21])
            self.assertEqual(g.action(a)["numbers"], [21])
            self.assertEqual(read.call_count, 1)
            self.assertEqual(read.call_args.args[0], url + "?p=1")
            self.assertEqual(
                g.action(dict(action="galleryPreview", url=url, number=21))[
                    "extension"
                ],
                "jpg",
            )
            self.assertEqual(read.call_count, 3)
        for x in (
            "http://ehgt.org/h/test",
            "https://127.0.0.1/h/test",
            "https://x.hath.network.bad/h/test",
            "https://ehgt.org@evil.test/h/path",
        ):
            with self.assertRaises(ValueError):
                g.image_url(x)

    def test_transient_gallery_connection(self):
        with patch.object(g.time, "sleep"), patch.object(g, "fetch", side_effect=[
            g.GalleryConnectionError("timeout"), '<img id="img" src="test">', ValueError("HTTP 429")
        ]) as read:
            self.assertEqual(g.gallery_html("test", 42).image, "test")
            with self.assertRaisesRegex(ValueError, "429"):
                g.gallery_html("test", 42)
            self.assertEqual(read.call_count, 3)

    def test_same_page_recovery(self):
        gallery = "https://e-hentai.org/g/22/abcdef1234/"
        link = "https://e-hentai.org/s/abcdef1234/22-1"
        listing = f'<a href="{link}">'
        first = """<img id="img" src="https://a.hath.network/h/1.jpg">
            <a id="loadfail" onclick="return nl('123-abc')">"""
        second = first.replace("a.hath", "b.hath")
        failure = g.PreviewConnectionError("HTTPS failed")
        with patch.dict(g.indexes, {}, clear=True), patch.object(
            g, "fetch", side_effect=[listing, first, failure, second, b"\xff\xd8\xfftest"]
        ) as read:
            self.assertEqual(g.public_page(gallery, 1)["number"], 1)
            self.assertEqual(read.call_args_list[3].args[0], link + "?nl=123-abc")
            self.assertEqual(read.call_args.args[0], "https://b.hath.network/h/1.jpg")
        for replacement in [second, second.replace("123-abc", "bad&url=other")]:
            with patch.dict(g.indexes, {}, clear=True), patch.object(
                g, "fetch", side_effect=[listing, first, failure, replacement, failure]
            ) as read:
                with self.assertRaises(g.PreviewConnectionError):
                    g.public_page(gallery, 1)
                self.assertEqual(read.call_count, 5)
        with patch.dict(g.indexes, {}, clear=True), patch.object(
            g, "fetch", side_effect=[listing, first, ValueError("HTTP 429")]
        ) as read:
            with self.assertRaisesRegex(ValueError, "429"):
                g.public_page(gallery, 1)
            self.assertEqual(read.call_count, 3)
