import json
import unittest
from pathlib import Path

root = Path(__file__).resolve().parents[1]


class Release(unittest.TestCase):
    def test_training_export_matches_source(self):
        html = (root / "index.html").read_text(encoding="utf-8")
        script, _ = json.JSONDecoder().raw_decode(
            html.split("const trainingScript=")[1]
        )
        self.assertEqual(
            script, (root / "train_project.py").read_text(encoding="utf-8")
        )

    def test_detector_export(self):
        html = (root / "index.html").read_text(encoding="utf8")
        script, _ = json.JSONDecoder().raw_decode(html.split("const visionScript=")[1])
        self.assertEqual(script, (root / "vision.py").read_text(encoding="utf8"))

    def test_desktop_files(self):
        for name in ("Install Desktop Windows.bat", "install-desktop-linux.sh"):
            installer = (root / name).read_text(encoding="utf-8")
            self.assertNotIn("*.py", installer)
            for file in [
                *root.glob("*.py"),
                root / "index.html",
                root / "projects.js",
                root / "studio-icon.svg",
            ]:
                self.assertIn(file.name, installer)

    def test_stable_channel(self):
        import studio, projects, tagger, optimizer, postcheck, hardware, vision
        for path in (projects.root, tagger.root, optimizer.root, postcheck.dbfile, hardware.root, vision.cache):
            self.assertIn("illustration-studio", path.parts)
        for d in (dict(action="gapStart"), dict(action="pageLearning", mode="auto"),
                  dict(action="batchStart", visualStudy=True), dict(action="optStart", adaptive={"on":True}),
                  dict(action="watchAdd",mode="study"), dict(action="optMeasure",quality=True)):
            with self.assertRaisesRegex(ValueError,"Studio Dev"):
                studio.stable_request(d)
        self.assertNotIn("updater", (root/"desktop.py").read_text(encoding="utf8"))
