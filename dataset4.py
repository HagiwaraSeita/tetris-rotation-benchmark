"""Generate unlabeled quarter turns next to uneven, solid stacked terrain.

The five height profiles have no overhangs and retain an empty edge
column so no complete rows remain. A legal starting placement
must be able to reach its position by falling vertically, contact the
terrain near a change of height, and be clear of the physical walls
and floor. Both nominally blocked and clear turns are included without
consulting any rotation system or assigning ground-truth answers.
"""

import argparse
from collections import Counter

from dataset2 import has_annotations
from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.io import ROOT, write_jsonl

WIDTH = 8
HEIGHT = 12
DATASET_PATH = "datasets/04-terrain/cases.jsonl"
TERRAIN = {
    "step": (0, 2, 2, 3, 3, 3, 3, 3),
    "ledge": (0, 2, 2, 5, 5, 5, 5, 5),
    "stairs": (0, 2, 3, 3, 4, 4, 5, 5),
    "valley": (0, 4, 2, 2, 2, 4, 4, 4),
    "pillar": (0, 2, 2, 5, 2, 2, 2, 2),
}
MIRROR_PIECE = {"J": "L", "L": "J", "S": "Z", "Z": "S"}
NON_O = tuple(piece for piece in SPAWN if piece != "O")


def occupied(heights):
    return {(x, y) for x, h in enumerate(heights) for y in range(HEIGHT - h, HEIGHT)}


def board_at(heights):
    blocks = occupied(heights)
    return ["".join("#" if (x, y) in blocks else "." for x in range(WIDTH))
            for y in range(HEIGHT)]


def shape(layout):
    return {(x, y) for y, row in enumerate(layout) for x, cell in enumerate(row)
            if cell != "."}


def translated(cells, ax, ay):
    return {(x + ax, y + ay) for x, y in cells}


def interior(cells):
    return all(1 <= x < WIDTH - 1 and 1 <= y < HEIGHT - 1 for x, y in cells)


def falls_clear(cells, blocks):
    """No solid cells may intersect a vertical approach from the top."""
    return not any((x, y - d) in blocks for x, y in cells
                   for d in range(1, y + 1))


def contact_columns(cells, blocks):
    contacts = {(x + dx, y + dy) for x, y in cells
                for dx, dy in ((-1, 0), (1, 0), (0, 1))}
    return {x for x, y in contacts & blocks}


def feature_columns(heights):
    return {column for x in range(1, WIDTH - 2) if heights[x] != heights[x + 1]
            for column in (x, x + 1)}


def candidates(heights):
    blocks = occupied(heights)
    features = feature_columns(heights)
    result = []
    for piece, grid in SPAWN.items():
        if piece == "O":
            continue
        layouts = [shape(layout) for layout in states(grid)]
        for orientation, layout in enumerate(layouts):
            for ax in range(-1, WIDTH):
                for ay in range(1, HEIGHT):
                    cells = translated(layout, ax, ay)
                    if (not interior(cells) or cells & blocks
                            or not falls_clear(cells, blocks)
                            or not contact_columns(cells, blocks) & features):
                        continue
                    for direction, delta in DIRECTIONS.items():
                        nominal = translated(layouts[(orientation + delta) % 4], ax, ay)
                        if interior(nominal):
                            result.append((piece, orientation, direction, ax, ay,
                                           bool(nominal & blocks)))
    return result


def choose_cases(heights, profile_index, orientation_counts):
    """Select 8 contrasting cases per profile, then reflect each.

    All six non-O pieces occur once per base profile; two rotating extra
    clear-turn pieces permit an exact 4-to-4 split between blocked and clear
    nominal turns. Orientations and directions are diversified across
    the deterministic sample instead of handpicking favorable engine
    predictions. The collision flag describes only the nominal pivot
    geometry; it is not an answer or a benchmark score.
    """
    pool = candidates(heights)
    blocked = {NON_O[(profile_index + i) % len(NON_O)] for i in range(4)}
    plan = [(piece, piece in blocked) for piece in NON_O]
    plan.extend((NON_O[(profile_index + i) % len(NON_O)], False) for i in range(2))
    chosen = []
    directions = Counter()
    used_starts = set()
    for piece, collides in plan:
        eligible = [c for c in pool if c[0] == piece and c[-1] == collides
                    and c[:2] + c[3:5] not in used_starts]
        if not eligible:
            raise ValueError(f"Terrain sample cannot cover {piece} / blocked={collides}")
        selected = min(eligible, key=lambda c: (
            orientation_counts[(c[0], c[1])],
            directions[c[2]],
            abs(c[3] - 2),
            c[1], c[4], c[3], c[2],
        ))
        chosen.append(selected)
        orientation_counts[(selected[0], selected[1])] += 1
        directions[selected[2]] += 1
        used_starts.add(selected[:2] + selected[3:5])
    return chosen


def cases():
    orientation_counts = Counter()
    for profile_index, (terrain, heights) in enumerate(TERRAIN.items()):
        for idx, (piece, orientation, direction, ax, ay, collides) in enumerate(
                choose_cases(heights, profile_index, orientation_counts), 1):
            cells = translated(shape(states(SPAWN[piece])[orientation]), ax, ay)
            for reflected in (False, True):
                current_heights = heights[::-1] if reflected else heights
                current_piece = MIRROR_PIECE.get(piece, piece) if reflected else piece
                current_orientation = (-orientation) % 4 if reflected else orientation
                current_direction = ("CCW" if direction == "CW" else "CW") if reflected else direction
                current_cells = sorted((WIDTH - 1 - x, y) for x, y in cells) if reflected else sorted(cells)
                side = "mirror" if reflected else "base"
                yield {
                    "id": f"D4-{terrain}-{idx:02d}-{side}-{current_piece}-{current_orientation}-{current_direction}",
                    "board": board_at(current_heights),
                    "piece": current_piece,
                    "orientation": current_orientation,
                    "cells": current_cells,
                    "direction": current_direction,
                    "terrain": terrain,
                    "profile_heights": list(current_heights),
                    "mirrored": reflected,
                    "nominal_collision": collides,
                    "expected": [],
                }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="overwrite manually annotated cases")
    args = parser.parse_args()
    if has_annotations(ROOT / DATASET_PATH) and not args.force:
        parser.error("existing cases contain annotations; use --force to overwrite them")
    write_jsonl(DATASET_PATH, cases())


if __name__ == "__main__":
    main()
