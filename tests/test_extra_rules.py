import unittest

from rotation_benchmark.rules import rotate
from rotation_benchmark.rules.extra import srs_plus_offsets, techmino_candidates
from rotation_benchmark.rules.srs import srs_offsets


def make_case(piece, orientation, direction, cells, obstacles=()):
    board = [list("........") for _ in range(8)]
    for x, y in obstacles:
        board[y][x] = "#"
    return dict(id="extra-fixture", piece=piece, orientation=orientation,
                direction=direction, cells=cells, board=["".join(r) for r in board])


class AdditionalRotationTests(unittest.TestCase):
    def test_srs_plus_i_order_and_mirror(self):
        self.assertEqual(srs_plus_offsets("I", 0, 1),
                         [(0, 0), (1, 0), (-2, 0), (-2, 1), (1, -2)])
        self.assertEqual(srs_plus_offsets("I", 2, 1),
                         [(0, 0), (-2, 0), (1, 0), (-2, -1), (1, 2)])
        for a, b in ((0, 1), (1, 0), (1, 2), (2, 1)):
            self.assertEqual(srs_plus_offsets("I", -a % 4, -b % 4),
                             [(-x, y) for x, y in srs_plus_offsets("I", a, b)])
        for p in "JLSTZO":
            for a in range(4):
                for b in ((a + 1) % 4, (a - 1) % 4):
                    self.assertEqual(srs_plus_offsets(p, a, b), srs_offsets(p, a, b))

    def test_srs_plus_prefers_other_i_side(self):
        case = make_case("I", 0, "CW", [(x, 3) for x in range(2, 6)], [(4, 4)])
        self.assertEqual(rotate(case, "srs")[1], [-2, 0])
        self.assertEqual(rotate(case, "srs-plus")[1], [1, 0])

    def test_ars_z_uses_alternate_centers_and_kicks(self):
        shift, kicks = techmino_candidates("techmino-ars-z", "T", 0, 1)
        self.assertEqual(shift, (0, -1))
        self.assertEqual(kicks, ((0, 0), (1, 0), (-1, 0)))
        self.assertEqual(techmino_candidates("techmino-ars-z", "I", 0, 1),
                         ((0, 0), ((0, 0), (0, -1), (0, -2))))
        self.assertEqual(techmino_candidates("techmino-ars-z", "I", 0, 1, False)[1],
                         ((0, 0),))

    def test_asc_prefers_floor_kick_after_downward_candidates(self):
        case = make_case("T", 0, "CW", [(3, 6), (2, 7), (3, 7), (4, 7)])
        self.assertEqual(rotate(case, "techmino-asc"),
                         ([(3, 5), (3, 6), (3, 7), (4, 6)], [0, -1]))
        self.assertNotEqual(rotate(case, "srs")[0], rotate(case, "techmino-asc")[0])
        case["trs_fresh_time"] = 0
        self.assertEqual(rotate(case, "techmino-asc"), (None, None))

    def test_asc_uses_21_candidates_for_pinned_version(self):
        shift, kicks = techmino_candidates("techmino-asc", "I", 0, 1)
        self.assertEqual(shift, (-1, 0))
        self.assertEqual(len(kicks), 21)
        self.assertEqual(kicks[:4], ((0, 0), (-1, 0), (0, 1), (-1, 1)))
        self.assertEqual(techmino_candidates("techmino-asc", "I", 0, 3)[1],
                         tuple((-x, y) for x, y in kicks))

    def test_c2_and_symmetric_variant_differ_in_priority(self):
        case = make_case("T", 0, "CW", [(3, 2), (2, 3), (3, 3), (4, 3)], [(3, 4)])
        self.assertEqual(rotate(case, "techmino-c2")[1], [-1, 0])
        self.assertEqual(rotate(case, "techmino-c2-sym")[1], [1, 0])
        self.assertEqual(techmino_candidates("techmino-c2-sym", "S", 0, 1)[1],
                         techmino_candidates("techmino-c2-sym", "Z", 0, 1)[1])

    def test_drs_center_moves_nominal_rotation(self):
        case = make_case("T", 0, "CW", [(3, 3), (2, 4), (3, 4), (4, 4)])
        actual, kick = rotate(case, "techmino-drs-weak")
        nominal, _ = rotate(case, "srs")
        self.assertEqual(actual, [(x, y - 1) for x, y in nominal])
        self.assertEqual(kick, [0, 0])
