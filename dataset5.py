"""Generate unlabeled rotation-insertion puzzles with genuine overhangs.

Ten explicit cavity templates are defined below. The privately constructed
geometric witness is a target footprint inside that cavity, not a labelled
answer. We only keep starting placements that can descend/slide from above
without rotation, require a nonzero displacement on the requested quarter
turn, and are within two cells horizontally/vertically of the witness.

The witness itself must be collision-free, supported by blocks and blocked
immediately above by an overhang. It must be unreachable by translation
alone (left/right/down, no rotation), and both footprints are clear of the
outer board boundaries. No SRS or other rotation system is queried during
case selection. We do not simulate line clearing or claim that a particular
engine can perform the insertion: T-notch names describe only the number of
hypothetical complete rows plus three blocked pivot corners if the geometric
witness occupies the cavity. Witness coordinates are not written to JSONL.
"""

import argparse
from collections import deque
from dataclasses import dataclass

from dataset2 import has_annotations
from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.io import ROOT, write_jsonl

WIDTH = 10
HEIGHT = 12
DATASET_PATH = "datasets/05-spin-insertion/cases.jsonl"
MIRROR_PIECE = {"J": "L", "L": "J", "S": "Z", "Z": "S"}
MIRROR_DIRECTION = {"CW": "CCW", "CCW": "CW"}
MAX_NEIGHBOR_DISTANCE = 2
MAX_STARTS_PER_DIRECTION = 2


@dataclass(frozen=True)
class Template:
    name: str
    subtype: str
    rows: tuple
    piece: str
    target_orientation: int
    target_anchor: tuple
    # Only T-notch variants name a row-completion count. This is a structural
    # description; none of these coordinates is a ground truth result.
    t_notch_rows: int | None = None

    def board(self):
        return ["." * WIDTH] * (HEIGHT - len(self.rows)) + list(self.rows)


# Rows are bottom-aligned. The dots in a filled bank include the cavity and
# entry shaft. A gap at the base keeps pre-existing rows from being complete.
TEMPLATES = (
    Template("t-down-double", "t-notch-double-like", (
        ".....####.", "###...####", "####.#####", "#########.", "#########."
    ), "T", 2, (3, 7), 2),
    Template("t-down-single", "t-notch-single-like", (
        ".....####.", "###....###", "####.#####", "#########.", "#########."
    ), "T", 2, (3, 7), 1),
    Template("t-side-triple", "t-notch-triple-like", (
        "####.#####", "####..####", "####.#####", "#########.", "#########."
    ), "T", 1, (3, 7), 3),
    Template("t-up-single", "t-notch-single-like", (
        "###..#####", "###...####", "#########.", "#########."
    ), "T", 0, (3, 8), 1),
    Template("hook-horizontal", "hook-under-overhang", (
        "###.######", "###...####", "#########.", "#########.", "#########."
    ), "J", 0, (3, 7)),
    Template("hook-vertical", "hook-stepped-pocket", (
        "####.#####", "####.#####", "###..#####", "#########.", "#########."
    ), "J", 3, (3, 7)),
    Template("zigzag-vertical", "zigzag-stepped-channel", (
        "####.#####", "####..####", "#####.####", "#########.", "#########."
    ), "S", 1, (3, 7)),
    Template("zigzag-horizontal", "zigzag-under-overhang", (
        "####..####", "###...####", "#########.", "#########.", "#########."
    ), "S", 0, (3, 7)),
    Template("i-tunnel", "i-horizontal-tunnel", (
        "######.###", "###....###", "######.###", "#########."
    ), "I", 0, (3, 8)),
    Template("i-covered-shaft", "i-covered-vertical-shaft", (
        ".....####.", "#####.####", "#####.####", "#####.####", "#####.####", "#########."
    ), "I", 1, (3, 7)),
)

LAYOUTS = {
    (piece, orientation): frozenset(
        (x, y) for y, row in enumerate(layout) for x, cell in enumerate(row)
        if cell != "."
    )
    for piece, grid in SPAWN.items()
    if piece != "O"
    for orientation, layout in enumerate(states(grid))
}


def footprint(piece, orientation, anchor):
    ax, ay = anchor
    return {(ax + x, ay + y) for x, y in LAYOUTS[piece, orientation]}


def anchor_for(piece, orientation, cells):
    layout = LAYOUTS[piece, orientation]
    anchor = (min(x for x, _ in cells) - min(x for x, _ in layout),
              min(y for _, y in cells) - min(y for _, y in layout))
    if footprint(piece, orientation, anchor) != set(map(tuple, cells)):
        raise ValueError("starting cells do not match orientation")
    return anchor


def legal(board, cells):
    return all(0 <= x < WIDTH and 0 <= y < HEIGHT and board[y][x] == "." for x, y in cells)


def interior(cells):
    return all(0 < x < WIDTH - 1 and 0 < y < HEIGHT - 1 for x, y in cells)


def blocked_by_stack(board, cells, dx, dy):
    return any(0 <= x + dx < WIDTH and 0 <= y + dy < HEIGHT
               and board[y + dy][x + dx] == "#" for x, y in cells)


def reachable_anchors(board, piece, orientation):
    """All legal placements reachable from the top by left/right/down only."""
    layout = LAYOUTS[piece, orientation]
    top = -min(y for _, y in layout)
    left = -min(x for x, _ in layout)
    right = WIDTH - 1 - max(x for x, _ in layout)
    seeds = [(x, top) for x in range(left, right + 1)
             if legal(board, footprint(piece, orientation, (x, top)))]
    queue = deque(seeds)
    seen = set(seeds)
    while queue:
        x, y = queue.popleft()
        for anchor in ((x - 1, y), (x + 1, y), (x, y + 1)):
            if anchor not in seen and legal(board, footprint(piece, orientation, anchor)):
                seen.add(anchor)
                queue.append(anchor)
    return seen


def connected_to_floor(board):
    """The fixed blocks form supported banks, not a floating obstacle trick."""
    blocks = {(x, y) for y, row in enumerate(board) for x, cell in enumerate(row) if cell == "#"}
    queue = deque(sorted((x, y) for x, y in blocks if y == HEIGHT - 1))
    seen = set(queue)
    while queue:
        x, y = queue.popleft()
        for neighbor in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if neighbor in blocks and neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return bool(blocks) and seen == blocks


def completed_rows(board, cells):
    # Hypothetical row occupancy only, not a line-clearing simulation.
    return sum(all(cell == "#" or (x, y) in cells for x, cell in enumerate(row))
               for y, row in enumerate(board))


def blocked_t_corners(board, anchor):
    ax, ay = anchor
    return sum(board[ay + y][ax + x] == "#" for x, y in ((0, 0), (2, 0), (0, 2), (2, 2)))


def insertion_witness(board, piece, target_orientation, target_anchor, reachable=None):
    cells = footprint(piece, target_orientation, target_anchor)
    if not interior(cells) or not legal(board, cells):
        return False
    if not (blocked_by_stack(board, cells, 0, -1) and blocked_by_stack(board, cells, 0, 1)):
        return False
    if reachable is None:
        reachable = reachable_anchors(board, piece, target_orientation)
    return target_anchor not in reachable


def close_footprints(first, second):
    return min(abs(x - u) + abs(y - v) for x, y in first for u, v in second) <= 2


def geometric_starts(board, piece, target_orientation, target_anchor, direction):
    """Nearest viable entry positions; no rotation engine's predictions used."""
    start_orientation = (target_orientation - DIRECTIONS[direction]) % 4
    reachable = reachable_anchors(board, piece, start_orientation)
    target_cells = footprint(piece, target_orientation, target_anchor)
    ax, ay = target_anchor
    candidates = []
    for x in range(ax - MAX_NEIGHBOR_DISTANCE, ax + MAX_NEIGHBOR_DISTANCE + 1):
        for y in range(ay - MAX_NEIGHBOR_DISTANCE, ay + MAX_NEIGHBOR_DISTANCE + 1):
            anchor = (x, y)
            start_cells = footprint(piece, start_orientation, anchor)
            nominal = footprint(piece, target_orientation, anchor)
            if (anchor not in reachable or not interior(start_cells)
                    or not interior(nominal) or legal(board, nominal)
                    or not close_footprints(start_cells, target_cells)):
                continue
            # Sorting uses only displacement, followed by stable coordinates.
            candidates.append(anchor)
    return sorted(candidates, key=lambda pos: (
        abs(ax - pos[0]) + abs(ay - pos[1]), abs(ay - pos[1]), pos[0], pos[1],
    ))


def cases():
    for template in TEMPLATES:
        board = template.board()
        target = template.target_anchor
        piece, end = template.piece, template.target_orientation
        if (len(board) != HEIGHT or any(len(row) != WIDTH or "." not in row for row in board)
                or not connected_to_floor(board)
                or not insertion_witness(board, piece, end, target)):
            raise ValueError(f"Invalid insertion template: {template.name}")
        if template.t_notch_rows is not None:
            cells = footprint(piece, end, target)
            if (piece != "T" or blocked_t_corners(board, target) < 3
                    or completed_rows(board, cells) != template.t_notch_rows):
                raise ValueError(f"Invalid T-notch description: {template.name}")
        pair_number = 0
        for direction, turn in DIRECTIONS.items():
            start = (end - turn) % 4
            for anchor in geometric_starts(board, piece, end, target, direction)[:MAX_STARTS_PER_DIRECTION]:
                pair_number += 1
                cells = footprint(piece, start, anchor)
                pair_id = f"D5-{template.name}-{pair_number:02d}"
                for reflected in (False, True):
                    current_piece = MIRROR_PIECE.get(piece, piece) if reflected else piece
                    current_orientation = (-start) % 4 if reflected else start
                    current_direction = MIRROR_DIRECTION[direction] if reflected else direction
                    current_cells = sorted((WIDTH - 1 - x, y) for x, y in cells) if reflected else sorted(cells)
                    current_board = [row[::-1] for row in board] if reflected else board.copy()
                    side = "mirror" if reflected else "base"
                    yield {
                        "id": f"{pair_id}-{side}-{current_piece}-{current_orientation}-{current_direction}",
                        "board": current_board,
                        "piece": current_piece,
                        "orientation": current_orientation,
                        "cells": current_cells,
                        "direction": current_direction,
                        "subtype": template.subtype,
                        "template": template.name,
                        "pair_id": pair_id,
                        "mirrored": reflected,
                        "expected": [],
                    }
        if pair_number == 0:
            raise ValueError(f"No legal entry found: {template.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="overwrite manually annotated source cases; edited copy is retained")
    args = parser.parse_args()
    path = ROOT / DATASET_PATH
    # The editor's independent work copy may contain labels that have not yet
    # been applied to cases.jsonl. Preserve those as well as applied labels.
    if (has_annotations(path) or has_annotations(path.with_name("cases.edited.jsonl"))) and not args.force:
        parser.error("existing source or edited copy contains annotations; use --force to regenerate the source")
    write_jsonl(DATASET_PATH, list(cases()))


if __name__ == "__main__":
    main()
