"""Generate floor-contact quarter turns with minimum boundary-shift labels."""

import argparse

from dataset2 import boundary_label, has_noncanonical_annotations
from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.io import ROOT, write_jsonl

WIDTH = 8
HEIGHT = 12
POSITIONS = ("center", "left", "right")
DATASET_PATH = "datasets/03-floor/cases.jsonl"


def cases():
    """Cover floor contact at center and corners for every non-O piece."""
    for position in POSITIONS:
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
                min_x = min(x for x, _ in local)
                max_x = max(x for x, _ in local)
                max_y = max(y for _, y in local)
                occupied_width = max_x - min_x + 1
                if position == "left":
                    occupied_left = 0
                elif position == "right":
                    occupied_left = WIDTH - occupied_width
                else:
                    occupied_left = (WIDTH - occupied_width) // 2

                anchor_x = occupied_left - min_x
                anchor_y = HEIGHT - 1 - max_y
                cells = sorted((x + anchor_x, y + anchor_y) for x, y in local)
                for direction in DIRECTIONS:
                    case = {
                        "id": f"D3-{position}-{piece}-{orientation}-{direction}",
                        "board": ["." * WIDTH] * HEIGHT,
                        "piece": piece,
                        "orientation": orientation,
                        "cells": cells,
                        "direction": direction,
                        "position": position,
                        "terrain": "floor",
                        "expected": [
                            boundary_label(cells, len(grid), anchor_x, anchor_y,
                                           direction, WIDTH, HEIGHT)
                        ],
                    }
                    if position != "center":
                        case["wall"] = position
                    yield case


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
