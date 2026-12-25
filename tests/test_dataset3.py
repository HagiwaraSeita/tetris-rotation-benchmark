import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from itertools import product
from pathlib import Path
from unittest.mock import patch

from dataset3 import DATASET_PATH, HEIGHT, POSITIONS, WIDTH, cases, main
from rotation_benchmark.geometry import DIRECTIONS, SPAWN
from rotation_benchmark.rules import RULES, blocked, rotate, supports_direction


class FloorDatasetTests(unittest.TestCase):
    def test_exhaustive_floor_inputs_are_legal_and_unlabeled(self):
        rows = list(cases())
        self.assertEqual(rows, list(cases()))
        combinations = {
            (case["position"], case["piece"], case["orientation"], case["direction"])
            for case in rows
        }
        expected = set(product(POSITIONS, set(SPAWN) - {"O"}, range(4), DIRECTIONS))
        self.assertEqual(combinations, expected)
        self.assertEqual(len(rows), 144)
        self.assertEqual(len({case["id"] for case in rows}), len(rows))

        for case in rows:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["expected"], [])
                self.assertNotIn("unlisted_score", case)
                self.assertEqual(case["board"], ["." * WIDTH] * HEIGHT)
                self.assertEqual(len(set(case["cells"])), 4)
                self.assertTrue(all(not blocked(case["board"], x, y)
                                    for x, y in case["cells"]))
                self.assertEqual(max(y for _, y in case["cells"]), HEIGHT - 1)
                xs = [x for x, _ in case["cells"]]
                position = case["position"]
                if position == "left":
                    self.assertEqual(min(xs), 0)
                    self.assertEqual(case["wall"], position)
                elif position == "right":
                    self.assertEqual(max(xs), WIDTH - 1)
                    self.assertEqual(case["wall"], position)
                else:
                    self.assertNotIn("wall", case)
                    self.assertGreaterEqual(min(xs), 2)
                    self.assertGreaterEqual(WIDTH - 1 - max(xs), 2)

    def test_center_predictions_are_independent_of_side_walls(self):
        padding = 6
        blank = "." * padding
        for case in cases():
            if case["position"] != "center":
                continue
            padded = {
                **case,
                "board": [blank + row + blank for row in case["board"]],
                "cells": [(x + padding, y) for x, y in case["cells"]],
            }
            for rule in RULES:
                if not supports_direction(rule, case["direction"]):
                    continue
                with self.subTest(case=case["id"], rule=rule):
                    actual, kick = rotate(case, rule)
                    enlarged, enlarged_kick = rotate(padded, rule)
                    if enlarged is not None:
                        enlarged = [(x - padding, y) for x, y in enlarged]
                    self.assertEqual((actual, kick), (enlarged, enlarged_kick))

    def test_predictions_are_independent_of_ceiling(self):
        padding = 6
        blank = ["." * WIDTH] * padding
        for case in cases():
            padded = {
                **case,
                "board": blank + case["board"],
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

    def test_regenerator_refuses_to_overwrite_annotations_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / DATASET_PATH
            path.parent.mkdir(parents=True)
            annotated = {**next(cases()), "expected": [{"cells": None}]}
            original = json.dumps(annotated) + "\n"
            path.write_text(original, encoding="utf-8")
            with patch("dataset3.ROOT", root), patch("dataset3.write_jsonl") as write:
                with patch("sys.argv", ["dataset3.py"]), redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        main()
                write.assert_not_called()
                with patch("sys.argv", ["dataset3.py", "--force"]):
                    main()
                write.assert_called_once()
            self.assertEqual(path.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
