import tempfile, unittest, json, sys, threading
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import optimizer as o, studio


def measured(x):
    return dict(frame=[x] * 8, face=[x] * 8, eyes=[[x] * 8, [x] * 8], boxes=[])


class Lab(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = patch.object(o, "root", Path(temp.name))
        root.start()
        self.addCleanup(root.stop)
        self.s = dict(
            id="experiment",
            name="test",
            base=dict(seed=42, positive="portrait", cfg=5),
            profile=o.profile([measured(0.4)]),
            weights=[55, 35, 10],
            step=0.3,
            lines=["lashes", "blush"],
            best=dict(tags=[], cfg=5),
            round=0,
            items=[],
            log=[],
            pending=[],
            next=None,
            margin=1,
            influence=8,
        )

    def test_paired_restart(self):
        calls = []

        def worker(ps, **kw):
            p = ps[0]
            calls.append(p)
            n = len(calls)
            studio.state["items"].append(dict(settings=p, id=str(n), file=str(n)))
            if n == 1:
                studio.state["stop"] = True

        with patch.dict(
            studio.state, items=[], busy=True, paused=False, stop=False
        ), patch.object(studio, "worker", worker), patch.object(
            studio, "api", return_value=b""
        ), patch.object(
            o, "guard"
        ), patch.object(
            o.vision, "Detector"
        ) as det:
            det.return_value.measure.side_effect = [measured(0.5), measured(0.41)] * 4
            o.run(studio, self.s, 2, 8)
            with o.database() as db:
                s = o.load(db, "experiment")
            self.assertEqual(len(s["pending"]), 1)
            o.run(studio, s, 2, 8)
            self.assertEqual(
                [p["seed"] for p in calls], [42, 42, 43, 43, 44, 44, 45, 45]
            )
            self.assertEqual(calls[4]["positive"], "portrait, lashes")
            self.assertEqual(len(s["log"]), 2)
            self.assertEqual(o.archived("8.png")["file"], "8")
            o.action(studio, dict(action="optVote", file="8", vote=-1))
            with o.database() as db:
                self.assertEqual(o.load(db, s["id"])["best"]["tags"], [0])
            o.action(studio, dict(action="optVote", file="8", vote=0))
            with o.database() as db:
                self.assertEqual(o.load(db, s["id"])["best"]["tags"], [0, 1])

    def test_no_false_promotion(self):
        s = self.s
        s["next"] = o.choice(s)
        s["pending"] = [
            dict(
                recipe=s["next"] if i % 2 else s["best"],
                file=str(i),
                points=95 if i % 2 else 40,
                eyes=[] if i == 3 else [55, 50],
            )
            for i in range(4)
        ]
        o.decide(s, {})
        self.assertEqual(s["best"]["tags"], [])
        self.assertEqual(
            o.grade(s["profile"], measured(0.4), s["weights"])["points"], 100
        )

    def test_invalid_limits(self):
        for n, h in [(0, 1), (1, 25), (25, 1), (-2, 8)]:
            with self.assertRaises(ValueError):
                o.action(studio, dict(action="optStart", batches=n, hours=h))

    def test_options_are_separate(self):
        with patch.object(studio, "options", return_value={"model":["fixture"]}):
            self.assertEqual(studio.action(dict(action="options"))["model"],["fixture"])
