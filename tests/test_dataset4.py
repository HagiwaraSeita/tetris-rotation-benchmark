import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from dataset4 import (
    HEIGHT, WIDTH, TERRAIN, MIRROR_PIECE, board_at, cases, contact_columns,
    falls_clear, feature_columns, has_annotations, interior, occupied, shape,
    translated,
)
from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.rules import RULES, rotate, supports_direction


class TerrainDatasetTests(unittest.TestCase):
    def test_coverage_and_diversity(self):
        rows = list(cases())
        self.assertEqual(len(rows), 80)
        self.assertEqual(len({row["id"] for row in rows}), 80)
        self.assertEqual(len({
            (tuple(row["board"]), row["piece"], row["orientation"],
             row["direction"], tuple(row["cells"])) for row in rows
        }), 80)
        self.assertEqual(Counter(row["terrain"] for row in rows),
                         {name: 16 for name in TERRAIN})
        self.assertEqual(Counter(row["direction"] for row in rows), {"CW": 40, "CCW": 40})
        for name in TERRAIN:
            subset = [row for row in rows if row["terrain"] == name]
            self.assertEqual({row["piece"] for row in subset}, set(SPAWN) - {"O"})
            self.assertEqual(Counter(row["nominal_collision"] for row in subset),
                             {True: 8, False: 8})
        self.assertEqual(rows, list(cases()))

    def test_legal_input_terrain_contact_and_nominal_collision(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                heights = row["profile_heights"]
                self.assertEqual(row["board"], board_at(heights))
                self.assertGreater(max(heights), min(heights))
                self.assertTrue(all("." in line for line in row["board"]))
                blocks = occupied(heights)
                cells = set(row["cells"])
                self.assertEqual(len(cells), 4)
                self.assertTrue(interior(cells))
                self.assertFalse(cells & blocks)
                self.assertTrue(falls_clear(cells, blocks))
                self.assertTrue(contact_columns(cells, blocks) & feature_columns(heights))
                layouts = [shape(layout) for layout in states(SPAWN[row["piece"]])]
                initial = layouts[row["orientation"]]
                ax = min(x for x, _ in cells) - min(x for x, _ in initial)
                ay = min(y for _, y in cells) - min(y for _, y in initial)
                self.assertEqual(cells, translated(initial, ax, ay))
                target = layouts[(row["orientation"] + DIRECTIONS[row["direction"]]) % 4]
                nominal = translated(target, ax, ay)
                self.assertTrue(interior(nominal))
                self.assertEqual(row["nominal_collision"], bool(nominal & blocks))
                self.assertEqual(row["expected"], [])
                self.assertNotIn("unlisted_score", row)

    def test_mirror_pairs(self):
        rows = list(cases())
        for base, mirror in zip(rows[::2], rows[1::2]):
            with self.subTest(case=base["id"]):
                self.assertFalse(base["mirrored"])
                self.assertTrue(mirror["mirrored"])
                self.assertEqual(mirror["terrain"], base["terrain"])
                self.assertEqual(mirror["board"], [line[::-1] for line in base["board"]])
                self.assertEqual(mirror["piece"], MIRROR_PIECE.get(base["piece"], base["piece"]))
                self.assertEqual(mirror["orientation"], (-base["orientation"]) % 4)
                self.assertNotEqual(mirror["direction"], base["direction"])
                self.assertEqual(mirror["cells"], sorted((WIDTH - 1 - x, y) for x, y in base["cells"]))
                self.assertEqual(mirror["nominal_collision"], base["nominal_collision"])

    def test_rules_return_only_legal_placements(self):
        for row in cases():
            blocks = occupied(row["profile_heights"])
            for rule in RULES:
                if supports_direction(rule, row["direction"]):
                    cells, _ = rotate(row, rule)
                    if cells is not None:
                        self.assertFalse(set(cells) & blocks)
                        self.assertTrue(all(0 <= x < WIDTH and 0 <= y < HEIGHT for x, y in cells))

    def test_annotation_guard(self):
        row = next(cases())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")
            self.assertFalse(has_annotations(path))
            annotated = {**row, "expected": [{"cells": None, "score": None}]}
            path.write_text(json.dumps(annotated) + "\n", encoding="utf-8")
            self.assertTrue(has_annotations(path))


if __name__ == "__main__":
    unittest.main()
