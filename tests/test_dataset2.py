import json
import tempfile
import unittest
from itertools import product
from pathlib import Path

from dataset2 import (
    HEIGHT, LABEL_SOURCE, SIDES, WIDTH, cases, has_annotations,
    has_noncanonical_annotations, minimum_boundary_shift, nominal_turn,
)
from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.rules import RULES, blocked, rotate, supports_direction


class WallDatasetTests(unittest.TestCase):
    def test_exhaustive_wall_inputs_and_labels_are_legal_and_unscored(self):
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
                self.assertEqual(len(case["expected"]), 1)
                label = case["expected"][0]
                self.assertEqual(label["source"], LABEL_SOURCE)
                self.assertIsNone(label["score"])
                self.assertNotIn("unlisted_score", case)
                self.assertEqual(case["board"], ["." * WIDTH] * HEIGHT)
                self.assertEqual(len(set(case["cells"])), 4)
                self.assertTrue(all(not blocked(case["board"], x, y)
                                    for x, y in case["cells"]))
                self.assertEqual(len(set(label["cells"])), 4)
                self.assertTrue(all(not blocked(case["board"], x, y)
                                    for x, y in label["cells"]))
                self.assert_minimum_label(case)
                xs = [x for x, _ in case["cells"]]
                if case["wall"] == "left":
                    self.assertEqual(min(xs), 0)
                else:
                    self.assertEqual(max(xs), WIDTH - 1)

    def assert_minimum_label(self, case):
        """Verify the answer against a brute-force translation search."""
        grid = SPAWN[case["piece"]]
        local = [(x, y) for y, row in enumerate(states(grid)[case["orientation"]])
                 for x, value in enumerate(row) if value != "."]
        anchor_x = min(x for x, _ in case["cells"]) - min(x for x, _ in local)
        anchor_y = min(y for _, y in case["cells"]) - min(y for _, y in local)
        nominal = nominal_turn(case["cells"], len(grid), anchor_x, anchor_y,
                               case["direction"])
        translations = []
        for dx, dy in product(range(-4, 5), repeat=2):
            candidate = sorted((x + dx, y + dy) for x, y in nominal)
            if all(not blocked(case["board"], x, y) for x, y in candidate):
                translations.append((abs(dx) + abs(dy), candidate))
        distance = min(distance for distance, _ in translations)
        winners = [candidate for amount, candidate in translations if amount == distance]
        self.assertEqual(winners, [case["expected"][0]["cells"]])

    def test_explicit_left_right_and_no_shift_labels(self):
        rows = {case["id"]: case for case in cases()}
        examples = {
            "D2-left-I-1-CW": [(0, 6), (1, 6), (2, 6), (3, 6)],
            "D2-right-I-1-CW": [(4, 6), (5, 6), (6, 6), (7, 6)],
            "D2-left-I-0-CW": [(2, 4), (2, 5), (2, 6), (2, 7)],
        }
        for case_id, expected in examples.items():
            self.assertEqual(rows[case_id]["expected"][0]["cells"], expected)

    def test_diagonal_corner_correction_is_independent(self):
        nominal = [(-1, 10), (-1, 11), (-1, 12), (0, 12)]
        self.assertEqual(minimum_boundary_shift(nominal, WIDTH, HEIGHT),
                         [(0, 9), (0, 10), (0, 11), (1, 11)])
        nominal = [(6, 12), (7, 12), (8, 11), (8, 12)]
        self.assertEqual(minimum_boundary_shift(nominal, WIDTH, HEIGHT),
                         [(5, 11), (6, 11), (7, 10), (7, 11)])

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

    def test_generated_labels_regenerate_but_noncanonical_labels_are_protected(self):
        case = json.loads(json.dumps(next(cases())))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.jsonl"
            self.assertFalse(has_noncanonical_annotations(path, cases()))
            rows = [
                ({**case, "expected": []}, False),
                (case, False),
                ({**case, "expected": [{"cells": None, "score": None}]}, True),
                ({**case, "expected": [{**case["expected"][0], "score": 1}]}, True),
                ({**case, "expected": [{**case["expected"][0], "source": "human"}]}, True),
                ({**case, "expected": [*case["expected"], {"cells": None, "score": None}]}, True),
                ({**case, "unlisted_score": 0}, True),
            ]
            for row, protected in rows:
                with self.subTest(row=row):
                    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
                    self.assertEqual(has_noncanonical_annotations(path, cases()), protected)


if __name__ == "__main__":
    unittest.main()
