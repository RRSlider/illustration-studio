import hashlib, io, json, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
import updater as u


class Update(unittest.TestCase):
    def test_staging_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            orig = base / ("app" if u.os.name == "nt" else "optimizer-app")
            orig.mkdir()
            (orig / "desktop.py").write_bytes(b"pass")
            rev = "a" * 40
            tree = "b" * 40
            data = b"print('sample')"
            digest = hashlib.sha1(b"blob 15\0" + data).hexdigest()
            z = io.BytesIO()
            with zipfile.ZipFile(z, "w") as archive:
                archive.writestr(f"illustration-studio-{rev}/desktop.py", data)
            entries = [dict(path="desktop.py", sha="c" * 40, mode="100644")]

            def fetch(url, *args):
                if url == u.API + "/commits/development":
                    return json.dumps(dict(sha=rev, commit=dict(tree=dict(sha=tree))))
                if url == u.API + "/git/trees/" + tree:
                    return json.dumps(dict(tree=entries))
                self.assertEqual(url, u.ARCHIVE + rev)
                return z.getvalue()

            with patch.multiple(
                u, BASE=base, CURRENT=orig, FILES=["desktop.py"], fetch=fetch
            ), patch.object(u, "verify") as verify:
                u.check()
                verify.assert_not_called()
                self.assertEqual(u.select(base), orig)
                entries[0]["sha"] = digest
                verify.side_effect = RuntimeError()
                u.check()
                self.assertEqual(u.select(base), orig)
                verify.side_effect = None
                u.check()
                self.assertEqual(u.select(base).name, "build-" + rev)
                self.assertEqual((orig / "desktop.py").read_bytes(), b"pass")
                self.assertTrue(u.change(False, True))
                self.assertEqual(u.select(base), orig)
                self.assertFalse(u.config(base)["enabled"])

    def test_dev_build_keeps_newer_local_fixes(self):
        base = "a"*40
        current = Path("build-" + "b"*40)
        cfg = dict(devBuild=current.name, devBase=base)
        with patch.object(u, "CURRENT", current), patch.object(u, "config", return_value=cfg), patch.object(
            u, "fetch", return_value=json.dumps(dict(sha=base, commit=dict(tree=dict(sha="c"*40))))
        ) as fetch:
            u.check()
            self.assertIn("includes", u.status)
            self.assertEqual(fetch.call_count, 1)
            cfg["devBase"] = "d"*40
            u.check()
            self.assertEqual(fetch.call_count, 3)

    def test_installer_list(self):
        for name in ("Install Desktop Windows.bat", "install-desktop-linux.sh"):
            text = Path(name).read_text()
            for f in u.FILES + ["launch.py"]:
                self.assertIn(f, text)
