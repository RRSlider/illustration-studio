import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio


class Mix(unittest.TestCase):
    def setUp(self):
        self.options = dict(
            model=["base"],
            sampler=["test"],
            scheduler=["normal"],
            lora=["style", "character"],
            vae=[],
        )
        self.p = dict(
            model="base",
            sampler="test",
            scheduler="normal",
            lora="",
            vae="",
            width=512,
            height=512,
            steps=12,
            seed=10,
            cfg=4,
            denoise=1,
            strength=0.65,
            clip=0.55,
            positive="garden",
            negative="",
            label="Test",
        )

    def test_four_paths(self):
        for style, character in [
            (False, False),
            (True, False),
            (False, True),
            (True, True),
        ]:
            p = dict(self.p)
            if style:
                p.update(lora="style")
            if character:
                p.update(
                    characterLora="character", characterStrength=0.9, characterClip=0.7
                )
            studio.validate(p, self.options)
            result = studio.build(p)
            graph = result["prompt"]
            self.assertEqual("8" in graph, style)
            self.assertEqual("10" in graph, character)
            if style:
                self.assertEqual(graph["8"]["inputs"]["strength_model"], 0.65)
                self.assertEqual(graph["8"]["inputs"]["strength_clip"], 0.55)
            if character:
                c = graph["10"]["inputs"]
                self.assertEqual(c["model"], ["8" if style else "1", 0])
                self.assertEqual(c["clip"], ["8" if style else "1", 1])
                self.assertEqual((c["strength_model"], c["strength_clip"]), (0.9, 0.7))
            last = "10" if character else "8" if style else "1"
            self.assertEqual(graph["5"]["inputs"]["model"], [last, 0])
            for i in ["3", "4"]:
                self.assertEqual(graph[i]["inputs"]["clip"], [last, 1])
            workflow = result["extra_data"]["extra_pnginfo"]["workflow"]
            self.assertEqual(len(workflow["nodes"]), len(graph))
            for _, src, out, dst, slot, _ in workflow["links"]:
                node = next(n for n in workflow["nodes"] if n["id"] == dst)
                self.assertEqual(
                    graph[str(dst)]["inputs"][node["inputs"][slot]["name"]],
                    [str(src), out],
                )

    def test_invalid(self):
        p = dict(
            self.p,
            lora="style",
            characterLora="character",
            characterStrength=0.8,
            characterClip=0.8,
        )
        for change in [
            dict(characterLora="missing"),
            dict(characterLora="style"),
            dict(characterClip=4),
            dict(characterStrength=float("nan")),
        ]:
            with self.assertRaises(ValueError):
                studio.validate({**p, **change}, self.options)
