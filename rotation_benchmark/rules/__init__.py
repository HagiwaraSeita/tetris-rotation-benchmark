from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.rules.srs import srs_offsets


def shape_cells(grid):
    return [(x, y) for y, row in enumerate(grid) for x, cell in enumerate(row) if cell != "."]


def top_left(cells):
    return min(x for x, _ in cells), min(y for _, y in cells)


def no_kick(piece, start, end):
    return [(0, 0)]


def horizontal_kick(piece, start, end):
    return [(0, 0), (1, 0), (-1, 0)]


RULES = {
    "srs": srs_offsets,
    "no-kick": no_kick,
    "horizontal-kick": horizontal_kick,
    "top-left": no_kick,
}


def rotate(case, rule):
    piece = case["piece"]
    start = case["orientation"]
    end = (start + DIRECTIONS[case["direction"]]) % 4
    layouts = states(SPAWN[piece])
    current = shape_cells(layouts[start])
    target = shape_cells(layouts[end])
    actual_x, actual_y = top_left(case["cells"])
    local_x, local_y = top_left(current)
    anchor_x, anchor_y = actual_x - local_x, actual_y - local_y
    if sorted((x + anchor_x, y + anchor_y) for x, y in current) != sorted(map(tuple, case["cells"])):
        raise ValueError(f"{case['id']}: cells do not match the supplied orientation")
    if rule == "top-left":
        target_x, target_y = top_left(target)
        anchor_x, anchor_y = actual_x - target_x, actual_y - target_y

    board = case["board"]
    for dx, dy in RULES[rule](piece, start, end):
        candidate = sorted((x + anchor_x + dx, y + anchor_y + dy) for x, y in target)
        if all(0 <= y < len(board) and 0 <= x < len(board[y]) and board[y][x] == "."
               for x, y in candidate):
            return candidate, [dx, dy]
    return None, None
