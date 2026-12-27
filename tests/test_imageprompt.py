import json
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

import tagger


class OpinionTests(unittest.TestCase):
    def setUp(self):
        self.st = SimpleNamespace(inference=threading.Lock(), lock=threading.Lock(), state={"busy": False})
        self.data = dict(general_tags=["sunlight, blue_hair,sunlight"], character_tags=[], copyright_tags=["example"])
        self.request = dict(action="promptAnalyze", image="YWJj")

    def test_payload(self):
        self.assertEqual(tagger.prompt_payload(json.dumps(self.data))["general_tags"], ["sunlight", "blue_hair"])
        with self.assertRaises(ValueError):
            tagger.prompt_payload('{"general_tags":["unfinished')
        for v in ({}, [], dict(self.data, general_tags=[]), dict(self.data, character_tags=[None])):
            with self.assertRaises(ValueError):
                tagger.prompt_payload(json.dumps(v))

    @patch.object(tagger, "prompt_ready", return_value=False)
    def test_offline(self, ready):
        self.assertFalse(tagger.prompt_action(self.st, dict(action="promptStatus"))["ready"])
        with self.assertRaisesRegex(ValueError, "Set up"):
            tagger.prompt_action(self.st, self.request)

    @patch.object(tagger, "prompt_ready", return_value=True)
    def test_locks(self, ready):
        with self.st.inference, self.assertRaisesRegex(ValueError, "queue"):
            tagger.prompt_action(self.st, self.request)
        self.st.state["busy"] = True
        with self.assertRaisesRegex(ValueError, "render"):
            tagger.prompt_action(self.st, self.request)
        self.assertFalse(self.st.inference.locked())

    @patch.object(tagger, "prompt_runtime", return_value="python")
    @patch.object(tagger, "prompt_ready", return_value=True)
    @patch.object(tagger, "release")
    @patch.object(tagger.subprocess, "Popen")
    def test_process(self, popen, *unused):
        proc = Mock(returncode=0)
        popen.return_value = proc
        proc.communicate.return_value = (json.dumps(self.data).encode(), b"")
        result = tagger.prompt_action(self.st, self.request)
        self.assertEqual(result["copyright_tags"], ["example"])
        self.assertEqual(popen.call_args.kwargs["env"]["HF_HUB_OFFLINE"], "1")
        proc.returncode = 42
        with self.assertRaisesRegex(ValueError, "Draft unchanged"):
            tagger.prompt_action(self.st, self.request)
        proc.returncode = 1
        with self.assertRaises(ValueError):
            tagger.prompt_action(self.st, self.request)
        self.assertFalse(self.st.inference.locked())
        self.assertIsNone(tagger._prompt_job)
