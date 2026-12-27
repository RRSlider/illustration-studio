from pathlib import Path
import sys, tempfile, unittest, json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import train_project as train


class ExportTests(unittest.TestCase):
    def test_export_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for split in ["train", "holdout"]:
                (root / split).mkdir()
                (root / split / "file.png").write_bytes(split.encode())
            (root / "train/file.txt").write_text("style, portrait")
            self.assertEqual(train.dataset(root), 1)
            (root / "holdout/file.png").write_bytes(b"train")
            with self.assertRaises(ValueError):
                train.dataset(root)
            checkpoint = root / "input.safetensors"
            checkpoint.touch()
            for family, script in [
                ("SDXL", "sdxl_train_network.py"),
                ("SD 1.5", "train_network.py"),
            ]:
                (root / script).touch()
                c = dict(
                    family=family,
                    precision="fp16",
                    steps=100,
                    save=50,
                    rank=16,
                    alpha=8,
                    batch=1,
                    size=512,
                    seed=42,
                    rate=0.0001,
                )
                (root / "training.json").write_text(json.dumps(c))
                conf = train.settings(root)
                args = train.command(conf, root, checkpoint, root / "result")
                self.assertIn(str(root / script), args)
                self.assertEqual(
                    "--cache_text_encoder_outputs" in args, family == "SDXL"
                )
                self.assertNotIn("holdout", train.config_text(c, root))
                self.assertIn('caption_extension = ".txt"', train.config_text(c, root))
                self.assertIn((root / "train").as_posix(), train.config_text(c, root))
