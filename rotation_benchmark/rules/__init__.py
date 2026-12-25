from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.rules.classic import classic_layout
from rotation_benchmark.rules.srs import srs_offsets
from rotation_benchmark.rules.trs import trs_offsets
from rotation_benchmark.rules.extra import EXTRA_RULES, srs_plus_offsets, techmino_candidates


def shape_cells(grid):
    return [(x, y) for y, row in enumerate(grid) for x, cell in enumerate(row) if cell != "."]


def top_left(cells):
    return min(x for x, _ in cells), min(y for _, y in cells)


RULES = ("srs", "nes", "sega-1988", "tgm1-ars", "techmino-trs", *EXTRA_RULES)


def supports_direction(rule, direction):
    return rule != "sega-1988" or direction == "CCW"


def blocked(board, x, y):
    return not (0 <= y < len(board) and 0 <= x < len(board[y])) or board[y][x] != "."


def rotate(case, rule):
    if not supports_direction(rule, case["direction"]):
        raise ValueError(f"{rule}: unsupported direction {case['direction']}")
    piece = case["piece"]
    start = case["orientation"]
    end = (start + DIRECTIONS[case["direction"]]) % 4
    layouts = states(SPAWN[piece])
    current = shape_cells(layouts[start])
    target = shape_cells(layouts[end])
    if rule in ("nes", "sega-1988", "tgm1-ars"):
        current = shape_cells(classic_layout(rule, piece, start, layouts[start]))
        target = shape_cells(classic_layout(rule, piece, end, layouts[end]))
    actual_x, actual_y = top_left(case["cells"])
    local_x, local_y = top_left(current)
    anchor_x, anchor_y = actual_x - local_x, actual_y - local_y
    if sorted((x + anchor_x, y + anchor_y) for x, y in current) != sorted(map(tuple, case["cells"])):
        raise ValueError(f"{case['id']}: cells do not match the supplied orientation")
    board = case["board"]
    offsets = [(0, 0)]
    if rule == "srs":
        offsets = srs_offsets(piece, start, end)
    elif rule == "srs-plus":
        offsets = srs_plus_offsets(piece, start, end)
    elif rule in EXTRA_RULES:
        shift, offsets = techmino_candidates(rule, piece, start, end, case.get("trs_fresh_time", 1) > 0)
        anchor_x += shift[0]
        anchor_y += shift[1]
    elif rule == "techmino-trs":
        offsets = trs_offsets(piece, start, end, case.get("trs_fresh_time", 1) > 0)
    elif rule == "tgm1-ars" and piece not in "IO":
        # The first colliding mino in row-major order determines whether a
        # horizontal-to-vertical J/L/T kick may be attempted.
        first_collision = next(
            (x for x, y in sorted(target, key=lambda cell: (cell[1], cell[0]))
             if blocked(board, x + anchor_x, y + anchor_y)),
            None,
        )
        if not (piece in "JLT" and start % 2 == 0 and first_collision == 1):
            offsets.extend([(1, 0), (-1, 0)])

    for dx, dy in offsets:
        candidate = sorted((x + anchor_x + dx, y + anchor_y + dy) for x, y in target)
        if all(not blocked(board, x, y) for x, y in candidate):
            return candidate, [dx, dy]
    return None, None
