"""Generate wall-touching quarter turns with minimum boundary-shift labels."""

import argparse
import json

from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.io import ROOT, write_jsonl

WIDTH = 8
HEIGHT = 12
ANCHOR_Y = 4
SIDES = ("left", "right")
DATASET_PATH = "datasets/02-walls/cases.jsonl"
LABEL_SOURCE = "minimum-boundary-shift"


def nominal_turn(cells, size, anchor_x, anchor_y, direction):
    """Rotate around the padded matrix's geometric pivot, without any kick."""
    cx = 2 * anchor_x + size - 1
    cy = 2 * anchor_y + size - 1
    result = []
    for x, y in cells:
        dx, dy = 2 * x - cx, 2 * y - cy
        if direction == "CW":
            result.append(((cx - dy) // 2, (cy + dx) // 2))
        elif direction == "CCW":
            result.append(((cx + dy) // 2, (cy - dx) // 2))
        else:
            raise ValueError(f"unsupported nominal turn: {direction}")
    return sorted(result)


def minimum_boundary_shift(cells, width, height):
    """Apply the smallest translation along each axis that fits the board.

    Legal x translations lie in [-min_x, width - 1 - max_x], and y translations
    have the analogous interval. Clamping zero to these intervals keeps a
    legal nominal turn unchanged and corrects each corner axis independently.
    This is geometry only: no rotation-system kick table is consulted.
    """
    low_x, high_x = -min(x for x, _ in cells), width - 1 - max(x for x, _ in cells)
    low_y, high_y = -min(y for _, y in cells), height - 1 - max(y for _, y in cells)
    if low_x > high_x or low_y > high_y:
        raise ValueError("nominal piece cannot fit within the board")
    dx = max(low_x, min(0, high_x))
    dy = max(low_y, min(0, high_y))
    return sorted((x + dx, y + dy) for x, y in cells)


def boundary_label(cells, size, anchor_x, anchor_y, direction, width, height):
    nominal = nominal_turn(cells, size, anchor_x, anchor_y, direction)
    return {
        "cells": minimum_boundary_shift(nominal, width, height),
        "score": None,
        "source": LABEL_SOURCE,
    }


def cases():
    """Enumerate each non-O piece, orientation and input on both walls.

    The occupied cells (not the padded rotation matrix) touch the wall.
    Vertical space is deliberately generous so floor and ceiling kicks do
    not determine the result on these otherwise empty boards. The O piece
    is omitted from manual labeling because its occupied cells do not rotate.
    """
    for side in SIDES:
        for piece, grid in SPAWN.items():
            if piece == "O":
                continue
            for orientation, layout in enumerate(states(grid)):
                local = [
                    (x, y)
                    for y, row in enumerate(layout)
                    for x, cell in enumerate(row)
                    if cell != "."
                ]
                anchor_x = (
                    -min(x for x, _ in local)
                    if side == "left"
                    else WIDTH - 1 - max(x for x, _ in local)
                )
                cells = sorted((x + anchor_x, y + ANCHOR_Y) for x, y in local)
                for direction in DIRECTIONS:
                    yield {
                        "id": f"D2-{side}-{piece}-{orientation}-{direction}",
                        "board": ["." * WIDTH] * HEIGHT,
                        "piece": piece,
                        "orientation": orientation,
                        "cells": cells,
                        "direction": direction,
                        "wall": side,
                        "expected": [
                            boundary_label(cells, len(grid), anchor_x, ANCHOR_Y,
                                           direction, WIDTH, HEIGHT)
                        ],
                    }


def has_annotations(path):
    """Protect human labels from accidentally regenerating the dataset."""
    if not path.exists():
        return False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            case = json.loads(line)
            if case.get("expected") or "unlisted_score" in case:
                return True
    return False


def has_noncanonical_annotations(path, generated_cases):
    """Allow exact generated labels, but preserve every other annotation.

    The generated rows are normalized as JSON to compare tuples with their
    stored list representation. The editor's separate draft files are never
    read or rewritten here.
    """
    if not path.exists():
        return False
    generated = {
        case["id"]: case for case in json.loads(json.dumps(list(generated_cases)))
    }
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            case = json.loads(line)
            if "unlisted_score" in case:
                return True
            if case.get("expected") and case != generated.get(case.get("id")):
                return True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force", action="store_true",
        help="overwrite manually annotated cases",
    )
    args = parser.parse_args()
    if has_noncanonical_annotations(ROOT / DATASET_PATH, cases()) and not args.force:
        parser.error("existing cases contain annotations; use --force to overwrite them")
    write_jsonl(DATASET_PATH, cases())


if __name__ == "__main__":
    main()
