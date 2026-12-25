import json
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dataset5 import (
    DATASET_PATH, HEIGHT, WIDTH, MIRROR_DIRECTION, MIRROR_PIECE, TEMPLATES,
    anchor_for, blocked_by_stack, blocked_t_corners, cases, close_footprints,
    completed_rows, connected_to_floor, footprint, insertion_witness, interior,
    legal, main, reachable_anchors,
)
from rotation_benchmark.editor import validate_result
from rotation_benchmark.geometry import DIRECTIONS, SPAWN
from rotation_benchmark.rules import RULES, rotate, supports_direction


class SpinInsertionDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(cases())

    def test_coverage_determinism_and_no_answers(self):
        self.assertEqual(len(self.rows), 32)
        self.assertEqual(len({row["id"] for row in self.rows}), 32)
        self.assertEqual(len({
            (tuple(row["board"]), row["piece"], row["orientation"],
             row["direction"], tuple(row["cells"])) for row in self.rows
        }), 32)
        self.assertEqual({row["piece"] for row in self.rows}, set(SPAWN) - {"O"})
        self.assertEqual(Counter(row["direction"] for row in self.rows), {"CW": 16, "CCW": 16})
        self.assertEqual({row["template"] for row in self.rows}, {template.name for template in TEMPLATES})
        self.assertTrue(all(row["expected"] == [] and "unlisted_score" not in row for row in self.rows))
        self.assertTrue(all("target_anchor" not in row and "target_cells" not in row for row in self.rows))
        self.assertEqual(self.rows, list(cases()))

    def test_each_case_has_accessible_start_and_independent_geometric_witness(self):
        for row in self.rows:
            with self.subTest(case=row["id"]):
                board = row["board"]
                self.assertEqual(len(board), HEIGHT)
                self.assertTrue(all(len(line) == WIDTH and "." in line for line in board))
                self.assertTrue(connected_to_floor(board))
                cells = set(row["cells"])
                piece, orientation = row["piece"], row["orientation"]
                self.assertEqual(len(cells), 4)
                self.assertTrue(interior(cells))
                self.assertTrue(legal(board, cells))
                anchor = anchor_for(piece, orientation, cells)
                self.assertIn(anchor, reachable_anchors(board, piece, orientation))
                end = (orientation + DIRECTIONS[row["direction"]]) % 4
                nominal = footprint(piece, end, anchor)
                self.assertTrue(interior(nominal))
                self.assertFalse(legal(board, nominal))
                # Reconstruct a witness from the exported inputs alone; no
                # hidden target in the JSONL and no rotation-engine output.
                target_reachable = reachable_anchors(board, piece, end)
                witnesses = []
                for dx in range(-2, 3):
                    for dy in range(-2, 3):
                        candidate = (anchor[0] + dx, anchor[1] + dy)
                        target = footprint(piece, end, candidate)
                        if (close_footprints(cells, target)
                                and insertion_witness(board, piece, end, candidate, target_reachable)):
                            self.assertTrue(blocked_by_stack(board, target, 0, -1))
                            self.assertTrue(blocked_by_stack(board, target, 0, 1))
                            self.assertIsNotNone(validate_result(row, sorted(target)))
                            witnesses.append((candidate, target))
                self.assertTrue(witnesses)
                if piece == "T":
                    expected_count = {"t-notch-single-like": 1, "t-notch-double-like": 2,
                                      "t-notch-triple-like": 3}[row["subtype"]]
                    self.assertTrue(any(blocked_t_corners(board, pos) >= 3
                                        and completed_rows(board, target) == expected_count
                                        for pos, target in witnesses))

    def test_mirror_pairs(self):
        for original, reflected in zip(self.rows[::2], self.rows[1::2]):
            with self.subTest(case=original["id"]):
                self.assertFalse(original["mirrored"])
                self.assertTrue(reflected["mirrored"])
                self.assertEqual(original["pair_id"], reflected["pair_id"])
                self.assertEqual(original["subtype"], reflected["subtype"])
                self.assertEqual(reflected["board"], [line[::-1] for line in original["board"]])
                self.assertEqual(reflected["piece"], MIRROR_PIECE.get(original["piece"], original["piece"]))
                self.assertEqual(reflected["orientation"], (-original["orientation"]) % 4)
                self.assertEqual(reflected["direction"], MIRROR_DIRECTION[original["direction"]])
                self.assertEqual(reflected["cells"], sorted((WIDTH - 1 - x, y) for x, y in original["cells"]))

    def test_rule_predictions_remain_legal(self):
        for row in self.rows:
            for rule in RULES:
                with self.subTest(case=row["id"], rule=rule):
                    if supports_direction(rule, row["direction"]):
                        cells, _ = rotate(row, rule)
                        if cells is not None:
                            self.assertTrue(legal(row["board"], cells))
                            self.assertEqual(len(cells), 4)

    def test_annotation_guard_protects_source_and_editor_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / DATASET_PATH
            path.parent.mkdir(parents=True)
            edited = path.with_name("cases.edited.jsonl")
            row = self.rows[0]
            plain = json.dumps(row) + "\n"
            labelled = json.dumps({**row, "expected": [{"cells": None, "score": None}]}) + "\n"
            with patch("dataset5.ROOT", root), patch("dataset5.write_jsonl") as write:
                path.write_text(labelled, encoding="utf-8")
                with patch("sys.argv", ["dataset5.py"]), self.assertRaises(SystemExit):
                    main()
                write.assert_not_called()
                path.write_text(plain, encoding="utf-8")
                edited.write_text(labelled, encoding="utf-8")
                with patch("sys.argv", ["dataset5.py"]), self.assertRaises(SystemExit):
                    main()
                write.assert_not_called()
                with patch("sys.argv", ["dataset5.py", "--force"]):
                    main()
                self.assertEqual(write.call_count, 1)
                self.assertEqual(edited.read_text(encoding="utf-8"), labelled)


if __name__ == "__main__":
    unittest.main()
