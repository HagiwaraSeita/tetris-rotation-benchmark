import json
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dataset5 import (
    HEIGHT, WIDTH, MIRROR_DIRECTION, MIRROR_PIECE, TEMPLATES, anchor_for,
    blocked_by_stack, cases as curated_cases, close_footprints, connected_to_floor,
    footprint, interior, legal, reachable_anchors,
)
from dataset6 import (
    DATASET_PATH, GEOMETRY_CLASSES, cases, geometry_class, input_key, main,
)
from rotation_benchmark.geometry import DIRECTIONS, SPAWN
from rotation_benchmark.rules import RULES, rotate, supports_direction


@lru_cache(maxsize=None)
def independent_reachability(board, piece, orientation):
    return reachable_anchors(board, piece, orientation)


class SpinDecisionDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(cases())
        cls.templates = {template.name: template for template in TEMPLATES}

    def test_size_diversity_and_no_ground_truth(self):
        self.assertEqual(len(self.rows), 1200)
        self.assertEqual(len({row["id"] for row in self.rows}), len(self.rows))
        self.assertEqual(len({input_key(row) for row in self.rows}), len(self.rows))
        self.assertTrue({input_key(row) for row in self.rows}.isdisjoint(
            input_key(row) for row in curated_cases()))
        self.assertEqual({row["piece"] for row in self.rows}, set(SPAWN) - {"O"})
        self.assertEqual(Counter(row["direction"] for row in self.rows), {"CW": 600, "CCW": 600})
        self.assertEqual(Counter(row["source_template"] for row in self.rows),
                         {name: 120 for name in self.templates})
        categories = Counter(row["geometry_class"] for row in self.rows)
        self.assertEqual(set(categories), set(GEOMETRY_CLASSES))
        self.assertTrue(all(value >= 200 for value in categories.values()))
        self.assertEqual({row["edit_count"] for row in self.rows}, {0, 1, 2})
        self.assertGreaterEqual(len({(row["source_template"], row["variant"]) for row in self.rows}), 300)
        self.assertTrue(all(row["expected"] == [] and "unlisted_score" not in row for row in self.rows))
        self.assertTrue(all("target_cells" not in row and "target_anchor" not in row for row in self.rows))
        self.assertEqual(self.rows, list(cases()))

    def test_custom_sample_size(self):
        small = list(cases(1))
        self.assertEqual(len(small), 20)
        self.assertEqual(len({input_key(row) for row in small}), 20)
        with self.assertRaisesRegex(ValueError, "positive"):
            list(cases(0))

    def test_board_variants_local_and_connected(self):
        for row in self.rows:
            with self.subTest(case=row["id"]):
                template = self.templates[row["source_template"]]
                base = template.board()
                reference = footprint(template.piece, template.target_orientation, template.target_anchor)
                if row["mirrored"]:
                    base = [line[::-1] for line in base]
                    reference = {(WIDTH - 1 - x, y) for x, y in reference}
                board = row["board"]
                self.assertEqual(len(board), HEIGHT)
                self.assertTrue(all(len(line) == WIDTH and "." in line for line in board))
                self.assertTrue(connected_to_floor(board))
                differences = {(x, y) for y in range(HEIGHT) for x in range(WIDTH)
                               if base[y][x] != board[y][x]}
                changes = {(edit["x"], edit["y"]) for edit in row["edits"]}
                self.assertEqual(differences, changes)
                self.assertEqual(len(changes), row["edit_count"])
                self.assertLessEqual(len(changes), 2)
                for edit in row["edits"]:
                    x, y, action = edit["x"], edit["y"], edit["action"]
                    self.assertTrue(0 < x < WIDTH - 1 and 0 < y < HEIGHT - 1)
                    self.assertTrue(any(max(abs(x - u), abs(y - v)) <= 1 for u, v in reference))
                    self.assertEqual((base[y][x], board[y][x]), ("#", ".") if action == "open" else (".", "#"))
                if len(changes) == 2:
                    (x, y), (u, v) = changes
                    self.assertLessEqual(abs(x - u) + abs(y - v), 2)

    def test_all_geometry_flags_using_independent_reference_helpers(self):
        # Recompute from inputs with the D5 geometry functions, rather than
        # trusting the optimized D6 analysis or template's internal witness.
        for row in self.rows:
            with self.subTest(case=row["id"]):
                board = tuple(row["board"])
                cells = set(row["cells"])
                piece, start = row["piece"], row["orientation"]
                end = (start + DIRECTIONS[row["direction"]]) % 4
                self.assertEqual(len(cells), 4)
                self.assertTrue(interior(cells))
                self.assertTrue(legal(board, cells))
                ax, ay = anchor_for(piece, start, cells)
                self.assertIn((ax, ay), independent_reachability(board, piece, start))
                nominal = footprint(piece, end, (ax, ay))
                self.assertTrue(interior(nominal))
                self.assertEqual(row["nominal_clear"], legal(board, nominal))
                reached = independent_reachability(board, piece, end)
                nearby_legal = nearby_regular = nearby_insertion = False
                for dx in range(-2, 3):
                    for dy in range(-2, 3):
                        anchor = ax + dx, ay + dy
                        target = footprint(piece, end, anchor)
                        if not (interior(target) and legal(board, target) and close_footprints(cells, target)):
                            continue
                        nearby_legal = True
                        if anchor in reached:
                            nearby_regular = True
                        elif (blocked_by_stack(board, target, 0, -1)
                              and blocked_by_stack(board, target, 0, 1)):
                            nearby_insertion = True
                self.assertEqual(row["nearby_legal_available"], nearby_legal)
                self.assertEqual(row["nearby_regular_available"], nearby_regular)
                self.assertEqual(row["nearby_insertion_available"], nearby_insertion)
                self.assertEqual(row["geometry_class"], geometry_class(legal(board, nominal), nearby_insertion))

    def test_mirrors_and_matched_counterfactuals(self):
        groups = defaultdict(list)
        direction_groups = defaultdict(list)
        for original, reflected in zip(self.rows[::2], self.rows[1::2]):
            with self.subTest(case=original["id"]):
                self.assertFalse(original["mirrored"])
                self.assertTrue(reflected["mirrored"])
                self.assertEqual(original["pair_id"], reflected["pair_id"])
                self.assertEqual(original["geometry_class"], reflected["geometry_class"])
                self.assertEqual(reflected["board"], [line[::-1] for line in original["board"]])
                self.assertEqual(reflected["piece"], MIRROR_PIECE.get(original["piece"], original["piece"]))
                self.assertEqual(reflected["orientation"], (-original["orientation"]) % 4)
                self.assertEqual(reflected["direction"], MIRROR_DIRECTION[original["direction"]])
                self.assertEqual(reflected["cells"], sorted((WIDTH - 1 - x, y) for x, y in original["cells"]))
            for row in (original, reflected):
                groups[row["match_id"]].append(row)
                direction_groups[row["direction_pair_id"]].append(row)
        matched = 0
        direct_counterfactuals = 0
        for members in groups.values():
            self.assertEqual(len({(r["piece"], r["orientation"], r["direction"], tuple(r["cells"]))
                                  for r in members}), 1)
            if len({row["geometry_class"] for row in members}) > 1:
                matched += 1
            for a, b in combinations(members, 2):
                distance = sum(x != y for ra, rb in zip(a["board"], b["board"]) for x, y in zip(ra, rb))
                if distance == 1 and a["geometry_class"] != b["geometry_class"]:
                    direct_counterfactuals += 1
        self.assertGreaterEqual(matched, 100)
        self.assertGreaterEqual(direct_counterfactuals, 100)
        contrasts = 0
        for members in direction_groups.values():
            self.assertEqual(len({(tuple(r["board"]), r["piece"], r["orientation"], tuple(r["cells"]))
                                  for r in members}), 1)
            if len({row["direction"] for row in members}) == 2 and len({row["geometry_class"] for row in members}) > 1:
                contrasts += 1
        self.assertGreaterEqual(contrasts, 50)

    def test_all_engine_predictions_are_legal_if_returned(self):
        for row in self.rows:
            for rule in RULES:
                if supports_direction(rule, row["direction"]):
                    result, _ = rotate(row, rule)
                    if result is not None:
                        self.assertTrue(legal(row["board"], result), (row["id"], rule))
                        self.assertEqual(len(result), 4)

    def test_annotations_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / DATASET_PATH
            path.parent.mkdir(parents=True)
            edited = path.with_name("cases.edited.jsonl")
            row = self.rows[0]
            plain = json.dumps(row) + "\n"
            labelled = json.dumps({**row, "expected": [{"cells": None, "score": None}]}) + "\n"
            with patch("dataset6.ROOT", root), patch("dataset6.write_jsonl") as write:
                path.write_text(labelled, encoding="utf-8")
                with patch("sys.argv", ["dataset6.py"]), self.assertRaises(SystemExit):
                    main()
                write.assert_not_called()
                path.write_text(plain, encoding="utf-8")
                edited.write_text(labelled, encoding="utf-8")
                with patch("sys.argv", ["dataset6.py"]), self.assertRaises(SystemExit):
                    main()
                write.assert_not_called()
                with patch("sys.argv", ["dataset6.py", "--force"]):
                    main()
                self.assertEqual(write.call_count, 1)
                self.assertEqual(edited.read_text(encoding="utf-8"), labelled)


if __name__ == "__main__":
    unittest.main()
