"""Generate unlabeled quarter-turn cases touching either vertical wall."""

import argparse
import json

from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.io import ROOT, write_jsonl

WIDTH = 8
HEIGHT = 12
ANCHOR_Y = 4
SIDES = ("left", "right")
DATASET_PATH = "datasets/02-walls/cases.jsonl"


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
                        "expected": [],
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force", action="store_true",
        help="overwrite manually annotated cases",
    )
    args = parser.parse_args()
    if has_annotations(ROOT / DATASET_PATH) and not args.force:
        parser.error("existing cases contain annotations; use --force to overwrite them")
    write_jsonl(DATASET_PATH, cases())


if __name__ == "__main__":
    main()
