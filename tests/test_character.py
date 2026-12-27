import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio
import tagger


class CharacterTests(unittest.TestCase):
    def test_top_three_without_general_or_rating_labels(self):
        rows = [dict(category=k, name=str(i)) for i, k in enumerate("0944444")]
        actual = tagger.character_scores(rows, [0.99, 0.98, 0.3, 0.04, 0.94, 0.7, 0.85])
        self.assertEqual(list(actual), ["4", "6", "5"])
        self.assertEqual(tagger.character_scores(rows, [0.03] * 7), {})

    def test_crop_scores_do_not_mix_with_general_labels(self):
        scores = dict(raw={"sky": 0.82}, characters={"example": 0.8})
        with patch.object(tagger, "analyze", return_value=scores) as analyze:
            result = studio.action(dict(action="analyze", pixels="", characters=True))
            analyze.assert_called_once_with("", characters=True)
        self.assertEqual(result, scores)
