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

    def adaptive(self):
        import postcheck, tagger

        with patch.object(tagger, "root", o.root), patch.object(
            postcheck, "dbfile", o.root / "lessons.sqlite"
        ):
            (o.root / "model.onnx").touch()
            (o.root / "selected_tags.csv").write_text(
                "name,category\nsolo,0\npurple_eyes,0\nglasses,0\nsmile,0\nvex,4\n"
            )
            self.s["base"].update(positive="solo, purple eyes, (smile:1.2), vex",
                                  negative="blur", styleTrigger="solo")
            self.s["adaptive"] = o.adaptive_settings(
                dict(priority="purple_eyes", locked="smile", unwanted="glasses",
                     strength=10, patience=1, mix=35), self.s["base"])
        return self.s

    def test_adaptive_guards(self):
        s = self.adaptive()
        a = s["adaptive"]
        self.assertEqual(a["wanted"], ["purple_eyes", "solo"])
        self.assertIn("solo", a["locked"])
        s["pending"] = []
        for v in (.1, .5):
            row = dict(points=80)
            o.evaluate(a, row, dict(purple_eyes=v, solo=0, glasses=v))
            s["pending"].append(row)
        self.assertIsNone(o.propose(s))
        s["pending"][0]["confidence"]["glasses"] = .9
        candidate = o.propose(s)
        self.assertEqual(o.plan(s, candidate, 42)["negative"], "blur, (glasses:1.10)")
        s["best"] = dict(tags=[], cfg=5, edits={"glasses": 150})
        self.assertIsNone(o.propose(s))

    def test_adaptive_feedback_resume_rollback_and_vote(self):
        s = self.adaptive()
        calls = []

        def worker(plans, **kw):
            calls.extend(plans)
            n = len(calls)
            studio.state["items"].append(dict(settings=plans[0], id=str(n), file=str(n)))
            if n == 2:
                studio.state["stop"] = True

        def predict(data, file):
            return dict(raw=dict(solo=.9, purple_eyes=.1 if len(calls) <= 2 else .9,
                                 glasses=.8 if len(calls) <= 6 else .95))

        with patch.dict(studio.state, items=[], busy=True, paused=False, stop=False), \
             patch.object(studio, "worker", worker), patch.object(studio, "api", return_value=b"x"), \
             patch.object(o, "guard"), patch.object(o, "awake", o.contextlib.nullcontext), \
             patch.object(o.vision, "Detector") as detector, \
             patch("tagger.analyze_bytes", side_effect=predict) as tag:
            detector.return_value.measure.return_value = measured(.4)
            o.run(studio, s, 4, 1)
            with o.database() as db:
                s = o.load(db, s["id"])
            self.assertEqual(len(s["pending"]), 2)
            o.run(studio, s, 4, 1)
            self.assertEqual(tag.call_count, 8, s["message"])
            self.assertEqual([p["seed"] for p in calls], [42,43,42,43,44,45,44,45])
            self.assertEqual(calls[4]["positive"], "solo, (purple eyes:1.10), (smile:1.2), vex")
            self.assertEqual(calls[6]["negative"], "blur, (glasses:1.10)")
            self.assertEqual(s["best"]["edits"], {"purple_eyes": 110})
            self.assertTrue(s["message"].startswith("Early stop"))
            self.assertEqual(s["items"][1]["settings"]["seed"], 42)
            self.assertEqual(s["log"][0]["decision"], "Promoted candidate")
            self.assertEqual(s["log"][1]["decision"], "Kept leader")
            o.revise(s, {"7": 1, "8": 1})
            self.assertIn("glasses", s["best"]["edits"])
            o.revise(s, {"7": -1})
            self.assertNotIn("glasses", s["best"]["edits"])
            self.assertEqual(s["log"][1]["decision"], "Passed in review")
            self.assertEqual(s["base"]["negative"], "blur")

    def test_pass_feedback_storage_and_scope(self):
        s = self.s
        s.update(message="Complete", items=[dict(file="a", recipe=s["best"])])
        with o.database() as db:
            o.save(db, s)

        def cast(vote, reasons):
            o.action(studio, dict(action="optVote", file="a", vote=vote, reasons=reasons))
            return o.action(studio, dict(action="optState"))

        self.assertEqual(cast(-1, [])["nextFocus"], {})
        state = cast(-1, ["Eyes", "Composition", "Eyes"])
        self.assertEqual(state["reasons"]["a"], ["Eyes", "Composition"])
        self.assertEqual(state["nextFocus"], {"Eyes": 1, "Composition": 1})
        self.assertFalse(o.feedback(dict(s, items=[]), state["reasons"]))
        self.assertFalse(o.feedback(dict(s, influence=0), state["reasons"]))
        self.assertFalse(o.feedback(dict(s, items=s["items"]+[dict(file="b")]*32), state["reasons"]))
        for vote, reasons in [(1, ["Missing tags"]), (-1, ["Matched tags"]), (0, ["Eyes"]), (-1, ["Unknown"]), (-1, "Face")]:
            with self.assertRaises(ValueError):
                cast(vote, reasons)
        self.assertEqual(cast(0, [])["reasons"], {})
        cast(-1, ["Anatomy"])
        self.assertFalse(cast(1, [])["nextFocus"])

    def test_pass_guides_variations_and_tag_trials(self):
        s = self.s
        s["focus"] = {"Face": 1}
        self.assertEqual(o.choice(s)["tags"], [1])
        s["influence"] = 0
        self.assertEqual(o.choice(s)["tags"], [0])
        s = self.adaptive()
        s["influence"] = 8
        a = s["adaptive"]
        a.update(priority=[], locked=[], wanted=["purple_eyes", "smile"], avoid=[])
        s["pending"] = [dict(confidence={"purple_eyes": .2, "smile": .15})]*2
        self.assertIn("smile", o.propose(s)["edits"])
        s["focus"] = {"Eyes": 1}
        self.assertIn("purple_eyes", o.propose(s)["edits"])
        a["locked"] = ["purple_eyes"]
        self.assertIn("smile", o.propose(s)["edits"])

    def test_focus_influences_next_decision_and_is_frozen_for_revision(self):
        s = self.s
        s["focus"] = {"Eyes": 1}
        s["next"] = o.choice(s)
        s["pending"] = [
            dict(recipe=s["next"] if i % 2 else s["best"], file=str(i),
                 face=50, frame=50, points=50, eyes=[90, 90] if i%2 else [40, 40])
            for i in range(4)
        ]
        s["items"] = list(s["pending"])
        o.decide(s, {})
        self.assertEqual(s["log"][0]["decision"], "Promoted candidate")
        self.assertEqual(s["log"][0]["focus"], {"Eyes": 1})
        o.revise(s, {"1": -1})
        self.assertEqual(s["log"][0]["decision"], "Passed in review")
        o.revise(s, {})
        self.assertEqual(s["log"][0]["decision"], "Promoted candidate")

    def test_keep_reasons_are_separate_and_reversible(self):
        s = self.s
        s.update(message="Complete", items=[dict(file="a", recipe=s["best"])])
        with o.database() as db:
            o.save(db, s)

        def cast(vote, reasons):
            o.action(studio, dict(action="optVote", file="a", vote=vote, reasons=reasons))
            return o.action(studio, dict(action="optState"))

        state = cast(1, ["Eyes", "Matched tags"])
        self.assertEqual(state["nextPreserve"], ["Eyes", "Matched tags"])
        self.assertFalse(state["nextFocus"])
        state = cast(-1, ["Lighting"])
        self.assertFalse(state["nextPreserve"])
        self.assertEqual(state["nextFocus"], {"Lighting": 1})
        state = cast(1, ["Face"])
        self.assertEqual(state["reasons"], {"a": ["Face"]})
        self.assertFalse(cast(0, [])["nextPreserve"])

    def test_kept_features_protect_against_regression(self):
        s = self.s
        s["next"] = o.choice(s)
        def row(i):
            return dict(file=str(i), recipe=s["next"] if i%2 else s["best"],
                        features=measured(.8 if i%2 else .4),
                        points=54 if i%2 else 50, face=50, frame=50, eyes=[50, 50])
        s["items"] = [row(0)]
        s["preserve"] = o.keep_examples(s, {"0": ["Eyes"]})
        s["pending"] = [row(i) for i in range(2, 6)]
        s["items"].extend(s["pending"])
        self.assertEqual(o.preservation_cost(s, row(0), row(2)), 0)
        self.assertEqual(o.preservation_cost(s, row(1), row(2)), 0)
        o.decide(s, {})
        self.assertEqual(s["log"][0]["decision"], "Kept leader")
        self.assertGreater(s["log"][0]["keepCost"], 4)
        o.revise(s, {})
        self.assertEqual(s["log"][0]["decision"], "Kept leader")
        s["influence"] = 0
        o.revise(s, {})
        self.assertEqual(s["log"][0]["decision"], "Promoted candidate")

    def test_requested_tag_preservation(self):
        s = self.adaptive()
        s["items"] = [dict(confidence={"solo": .9, "purple_eyes": .1})]
        s["preserve"] = {"Matched tags": [0]}
        drop = dict(confidence={"solo": .1, "purple_eyes": .95})
        self.assertGreater(o.preservation_cost(s, s["items"][0], drop), 0)
        self.assertEqual(o.preservation_cost(s, drop, s["items"][0]), 0)

    def test_project_memory_is_scoped_and_survives_older_experiments(self):
        s = self.s
        s.update(project="mine", projectMemory=True, message="Complete")
        with o.database() as db:
            o.save(db, s)
            def make(code, owner, shared):
                source = dict(s, id=code, project=owner, projectMemory=shared, lines=["blush"])
                source["items"] = [dict(file=code, project=owner, recipe=dict(tags=[0]),
                                        features=measured(.4), frame=50, points=50, eyes=[50], face=50)]
                source["items"] += [dict(file=str(i), project=owner) for i in range(40)]
                o.save(db, source)
            make("old", "mine", True)
            make("private", "mine", False)
            make("elsewhere", "other", True)
            make("another", "mine", True)
            liked = {k:["Eyes"] for k in ("old", "private", "elsewhere")}
            focus, keep, count = o.review_memory(db, s, {"another":["Face"]}, liked, True)
            self.assertEqual((focus, keep, count), ({"Face":1}, {"Eyes":["old"]}, 2))
            self.assertEqual(s["anchors"]["old"]["recipe"]["tags"], [1])
            s["preserve"] = keep
            self.assertGreater(o.preservation_cost(s, dict(features=measured(.4)),
                                                   dict(features=measured(.8))), 0)
            self.assertEqual(o.review_memory(db, s, {}, {}), ({}, {}, 0))
            s["projectMemory"] = False
            self.assertEqual(o.review_memory(db, s, {}, liked), ({}, {}, 0))
