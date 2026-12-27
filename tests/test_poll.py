from pathlib import Path
import sys, unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio


class UpdateTests(unittest.TestCase):
    def test_deltas(self):
        with patch.dict(studio.state, items=[{"id": "one"}, {"id": "two"}]):
            self.assertEqual(len(studio.action({"action": "state"})["items"]), 2)
            self.assertEqual(
                studio.action(dict(action="state", after=1, last="one"))["items"],
                [{"id": "two"}],
            )
            self.assertEqual(
                studio.action(dict(action="state", after=2, last="two"))["items"], []
            )
            self.assertEqual(
                len(
                    studio.action(dict(action="state", after=1, last="stale"))["items"]
                ),
                2,
            )
