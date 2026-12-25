import json
import tempfile
import unittest
from itertools import product
from pathlib import Path

from dataset2 import HEIGHT, SIDES, WIDTH, cases, has_annotations
from rotation_benchmark.geometry import DIRECTIONS, SPAWN
from rotation_benchmark.rules import RULES, blocked, rotate, supports_direction


class WallDatasetTests(unittest.TestCase):
    def test_exhaustive_wall_inputs_are_legal_and_unlabeled(self):
        rows = list(cases())
        expected = set(product(SIDES, set(SPAWN) - {"O"}, range(4), DIRECTIONS))
        combinations = {
            (case["wall"], case["piece"], case["orientation"], case["direction"])
            for case in rows
        }
        self.assertEqual(combinations, expected)
        self.assertEqual(len(rows), 96)
        self.assertEqual(len({case["id"] for case in rows}), len(rows))

        for case in rows:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["expected"], [])
                self.assertNotIn("unlisted_score", case)
                self.assertEqual(case["board"], ["." * WIDTH] * HEIGHT)
                self.assertEqual(len(set(case["cells"])), 4)
                self.assertTrue(all(not blocked(case["board"], x, y)
                                    for x, y in case["cells"]))
                xs = [x for x, _ in case["cells"]]
                if case["wall"] == "left":
                    self.assertEqual(min(xs), 0)
                else:
                    self.assertEqual(max(xs), WIDTH - 1)

    def test_vertical_boundaries_do_not_affect_predictions(self):
        padding = 6
        blank = ["." * WIDTH] * padding
        for case in cases():
            padded = {
                **case,
                "board": blank + case["board"] + blank,
                "cells": [(x, y + padding) for x, y in case["cells"]],
            }
            for rule in RULES:
                if not supports_direction(rule, case["direction"]):
                    continue
                with self.subTest(case=case["id"], rule=rule):
                    actual, kick = rotate(case, rule)
                    enlarged, enlarged_kick = rotate(padded, rule)
                    if enlarged is not None:
                        enlarged = [(x, y - padding) for x, y in enlarged]
                    self.assertEqual((actual, kick), (enlarged, enlarged_kick))
                    if actual is not None:
                        self.assertTrue(all(not blocked(case["board"], x, y)
                                            for x, y in actual))

    def test_regenerator_protects_manual_annotations(self):
        case = next(cases())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.jsonl"
            self.assertFalse(has_annotations(path))
            for annotations in ({"expected": []}, {"expected": [{"cells": None}]},
                                {"expected": [], "unlisted_score": 0}):
                with self.subTest(annotations=annotations):
                    path.write_text(json.dumps({**case, **annotations}) + "\n",
                                    encoding="utf-8")
                    self.assertEqual(has_annotations(path),
                                     bool(annotations["expected"]) or
                                     "unlisted_score" in annotations)


if __name__ == "__main__":
    unittest.main()
