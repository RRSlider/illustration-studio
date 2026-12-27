import sys, unittest, subprocess, tempfile, json, urllib.request, os
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import postcheck as pc


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = patch.object(pc, "dbfile", Path(temp.name) / "test.sqlite")
        db.start()
        self.addCleanup(db.stop)

    def test_links(self):
        self.assertEqual(
            pc.postid("https://danbooru.donmai.us/posts/42?tags=cloud#x"), 42
        )
        for u in [
            "http://danbooru.donmai.us/posts/1",
            "https://example.org/posts/1",
            "https://danbooru.donmai.us/posts/",
            "file:///tmp/x",
        ]:
            with self.assertRaises(ValueError):
                pc.postid(u)

    def test_predictions_before_learning(self):
        raw = {"sky": 0.31, "hat": 0.71}
        one = pc.check(1, "a", raw, {"sky"}, True)
        self.assertEqual(one["scores"], raw)
        for i, d in [(1, "a"), (1, "b"), (2, "a")]:
            again = pc.check(i, d, raw, {"sky"}, True)
            self.assertTrue(again["duplicate"])
            self.assertEqual(again["count"], 1)
            self.assertEqual(again["scores"], raw)
        test = pc.check(2, "b", raw, {"sky"}, False)
        self.assertGreater(test["scores"]["sky"], raw["sky"])
        self.assertLess(test["scores"]["hat"], raw["hat"])
        self.assertEqual(test["count"], 1)
        self.assertEqual(pc.forget(1), 0)
        self.assertEqual(pc.check(2, "b", raw, {}, False)["scores"], raw)

    def test_offline_link_pipeline(self):
        with patch.object(pc, "load", return_value=(b"fixture", {"sky"})), patch.object(
            pc.tagger,
            "analyze_bytes",
            return_value={"raw": {"sky": 0.9}, "preview": "test"},
        ) as model:
            out = pc.run({"url": "https://danbooru.donmai.us/posts/24", "learn": False})
            self.assertEqual(out["truth"], ["sky"])
            self.assertFalse(out["learned"])
            model.assert_called_once_with(b"fixture", True)

    def test_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    str(root / "studio.py"),
                    "--tagger",
                    "--no-browser",
                ],
                cwd=tmp,
                stdout=subprocess.PIPE,
                text=True,
            )
            try:
                url = proc.stdout.readline().strip().split()[-1]
                self.assertTrue(url.endswith("#analyzer"))
                with urllib.request.urlopen(url, timeout=5) as r:
                    self.assertIn(b'id="postUrl"', r.read())
                link = url.split("#")[0]
                req = urllib.request.Request(
                    link,
                    b'{"action":"state"}',
                    {
                        "Origin": link.rsplit("/", 2)[0],
                        "Content-Type": "application/json",
                    },
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    self.assertFalse(json.load(r)["busy"])
            finally:
                proc.terminate()
                proc.wait(timeout=10)
                proc.stdout.close()

    def test_launchers(self):
        if os.name == "nt":
            for name in ["Start Windows.bat", "Start Tagger Windows.bat"]:
                subprocess.run(
                    ["cmd.exe", "/d", "/c", "call", name, "--help"],
                    cwd=root,
                    check=True,
                    timeout=15,
                )
        else:
            for name in ["start-linux.sh", "start-tagger-linux.sh"]:
                subprocess.run(
                    ["sh", str(root / name), "--help"], check=True, timeout=10
                )
