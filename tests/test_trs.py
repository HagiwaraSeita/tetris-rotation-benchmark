import unittest

from rotation_benchmark.rules import rotate
from rotation_benchmark.rules.trs import trs_offsets


class TrsTests(unittest.TestCase):
    def test_i_prioritizes_upward_kick_while_fresh(self):
        case = {
            "id": "trs-i-kick",
            "piece": "I",
            "orientation": 0,
            "direction": "CW",
            "cells": [(x, 3) for x in range(2, 6)],
            "board": ["........"] * 5 + ["....#...", "........"],
        }
        self.assertEqual(rotate(case, "techmino-trs")[1], [0, -1])
        case["trs_fresh_time"] = 0
        self.assertEqual(rotate(case, "techmino-trs")[1], [1, 0])

    def test_mirror_reverses_turn_and_horizontal_offset(self):
        self.assertEqual(trs_offsets("L", 0, 1)[:3], ((0, 0), (-1, 0), (-1, -1)))
