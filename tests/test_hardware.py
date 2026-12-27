import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import hardware as hw
import projects
import studio


def job():
    graph = {
        "1": dict(class_type="CheckpointLoaderSimple", inputs=dict(ckpt_name="XL")),
        "2": dict(class_type="EmptyLatentImage", inputs=dict(width=960, height=640, batch_size=1)),
        "3": dict(class_type="KSampler", inputs=dict(steps=24, sampler_name="euler")),
        "4": dict(class_type="CLIPTextEncode", inputs=dict(text="private subject")),
    }
    return dict(prompt=[0, "id", graph], status=dict(status_str="success", messages=[
        ["execution_start", {"timestamp": 1000}],
        ["execution_success", {"timestamp": 1201000}]]))


class Performance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for module in (hw, projects):
            m = patch.object(module, "root", Path(tmp.name) / module.__name__)
            m.start()
            self.addCleanup(m.stop)
        self.info = dict(total=7549, free=1400, battery=False, hot=55, backend="cpu", vram=0)

    def test_tiers(self):
        self.assertEqual(hw.recommend(self.info), "Conservative")
        self.info.update(backend="cuda", total=32768, vram=16384)
        self.assertEqual(hw.recommend(self.info), "Workstation")
        self.info.update(vram=8192)
        self.assertEqual(hw.recommend(self.info), "Performance")
        self.info.update(vram=4096)
        self.assertEqual(hw.recommend(self.info), "Balanced")
        self.info.update(battery=True)
        self.assertEqual(hw.recommend(self.info), "Eco")

    def test_limits(self):
        config = dict(hw.defaults, mode="Custom", plugged=True, reserve=1300)
        hw.configure(config)
        self.assertEqual(hw.current()[1], config)
        limits = hw.policy(config, self.info)
        self.assertFalse(hw.hold(self.info, config, limits))
        for changed in (dict(battery=True), dict(hot=85), dict(free=1200)):
            self.assertTrue(hw.hold(self.info | changed, config, limits))
        for changed in (dict(mode="unknown"), dict(reserve=-1), dict(temperature=95),
                        dict(threads=True), dict(learn="yes")):
            with self.assertRaises(ValueError):
                hw.configure(config | changed)

    def test_cache_and_history(self):
        def api(route):
            if route == "system_stats":
                return {"devices": [dict(type="cpu", name="cpu", vram_total=2**33)]}
            self.assertEqual(route, "history?max_items=32")
            return {"one": job()}
        with patch.object(hw, "measure", return_value=7) as measure:
            hw.benchmark(api)
            report = hw.benchmark(api)
            self.assertEqual(measure.call_count, 1)
            report = hw.benchmark(api, True)
            self.assertEqual(measure.call_count, 2)
        self.assertEqual(report["info"]["vram"], 0)
        self.assertEqual(len(report["samples"]), 1)
        self.assertEqual(report["samples"][0]["seconds"], 1200)
        for f in hw.root.glob("*"):
            self.assertNotIn("private subject", f.read_text())

    def test_exclusions(self):
        h = job()
        h["status"]["status_str"] = "error"
        self.assertIsNone(hw.sample(h))
        h = job()
        h["status"]["messages"].append(["execution_cached", dict(nodes=["3"])])
        self.assertIsNone(hw.sample(h))
        h = job()
        h["prompt"][2]["2"]["inputs"]["batch_size"] = 3
        self.assertIsNone(hw.sample(h))
        self.assertIsNone(hw.sample({}))

    def test_wait_then_interruption(self):
        pid = "b" * 32
        plans = [dict(label="first"), dict(label="second")]
        projects.batch(pid, plans)
        def api(route, data=None):
            if route == "queue":
                return dict(queue_running=[], queue_pending=[])
            self.assertEqual(route, "prompt")
            raise ValueError("lost connection")
        with patch.dict(studio.state, project=pid, busy=True, stop=False, paused=False), \
             patch.object(studio, "desktop_mode", True), patch.object(studio, "build", return_value={}), \
             patch.object(studio, "api", side_effect=api), patch.object(studio.time, "sleep") as sleep, \
             patch.object(hw, "sensors", side_effect=[self.info | dict(free=100), self.info.copy()]):
            studio.worker(plans)
            sleep.assert_called_once()
            self.assertEqual(studio.action(dict(action="unfinished", project=pid)), plans[1:])
            self.assertEqual(projects.batch("f"*32), [])
            self.assertEqual(studio.action(dict(action="discardBatch", project=pid)), [])


class QueueControl(unittest.TestCase):
    def test_session_pause_and_resume(self):
        with patch.object(hw,"suspended",__import__("threading").Event()):
            hw.suspended.set()
            self.assertIn("Tasks",hw.hold({}, {}, {}))
            hw.suspended.clear()
            self.assertEqual(hw.hold(dict(free=None,hot=None),dict(plugged=False),{}),"")
