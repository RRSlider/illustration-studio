from pathlib import Path
import unittest
import optimizer, postcheck, projects, tagger, vision


class DevIsolation(unittest.TestCase):
    def test_storage(self):
        for path in [optimizer.root, postcheck.dbfile, projects.root, tagger.root, vision.cache]:
            self.assertIn("illustration-studio-dev", path.parts)
            self.assertNotIn("illustration-studio", path.parts)

    def test_installers(self):
        root = Path(__file__).resolve().parents[1]
        linux = (root / "install-desktop-linux.sh").read_text()
        windows = (root / "Install Desktop Windows.bat").read_text()
        self.assertIn("illustration-studio-dev/desktop", linux)
        self.assertIn("illustration-studio-dev.desktop", linux)
        self.assertIn(r"%LOCALAPPDATA%\IllustrationStudioDev", windows)
        self.assertIn("Illustration Studio Dev.lnk", windows)
