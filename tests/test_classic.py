import unittest

from rotation_benchmark.rules import rotate, supports_direction


def case(piece, cells, obstacles=(), direction="CW"):
    return {
        "id": "classic-test",
        "piece": piece,
        "orientation": 0,
        "direction": direction,
        "cells": cells,
        "board": [
            "".join("#" if (x, y) in obstacles else "." for x in range(8))
            for y in range(8)
        ],
    }


class ClassicRotationTests(unittest.TestCase):
    def test_nes_i_toggles_to_one_vertical_state(self):
        cells = [(2, 3), (3, 3), (4, 3), (5, 3)]
        clockwise = rotate(case("I", cells), "nes")
        self.assertEqual(clockwise, ([(4, y) for y in range(1, 5)], [0, 0]))
        self.assertEqual(clockwise, rotate(case("I", cells, direction="CCW"), "nes"))

    def test_sega_supports_only_counterclockwise(self):
        self.assertFalse(supports_direction("sega-1988", "CW"))
        self.assertTrue(supports_direction("sega-1988", "CCW"))

    def test_ars_right_kick_and_center_column_restriction(self):
        cells = [(3, 2), (2, 3), (3, 3), (4, 3)]
        self.assertEqual(
            rotate(case("T", cells, [(2, 2)], direction="CCW"), "tgm1-ars")[1],
            [1, 0],
        )
        self.assertEqual(rotate(case("T", cells, [(4, 2)]), "tgm1-ars")[1], [-1, 0])
        self.assertEqual(rotate(case("T", cells, [(3, 1)]), "tgm1-ars"), (None, None))

    def test_ars_i_does_not_kick(self):
        cells = [(2, 3), (3, 3), (4, 3), (5, 3)]
        self.assertEqual(rotate(case("I", cells, [(4, 4)]), "tgm1-ars"), (None, None))
