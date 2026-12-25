"""Generate and evaluate unobstructed quarter turns on an empty board."""

from rotation_benchmark.geometry import DIRECTIONS, SPAWN
from rotation_benchmark.io import write_jsonl

SIZE = 8
ANCHOR = (2, 2)


def occupied(grid):
    return sorted(
        (ANCHOR[0] + x, ANCHOR[1] + y)
        for y, row in enumerate(grid)
        for x, cell in enumerate(row)
        if cell != "."
    )


def expected_turn(cells, size, direction):
    """Rotate the supplied cells about the SRS pivot in doubled coordinates."""
    cx, cy = (2 * origin + size - 1 for origin in ANCHOR)
    rotated = []
    for x, y in cells:
        dx, dy = 2 * x - cx, 2 * y - cy
        if direction == "CW":
            rotated.append(((cx - dy) // 2, (cy + dx) // 2))
        else:
            rotated.append(((cx + dy) // 2, (cy - dx) // 2))
    return sorted(rotated)


def cases():
    for piece, grid in SPAWN.items():
        cells = occupied(grid)
        for orientation in range(4):
            for direction in DIRECTIONS:
                yield {
                    "id": f"D1-{piece}-{orientation}-{direction}",
                    "board": ["." * SIZE] * SIZE,
                    "piece": piece,
                    "orientation": orientation,
                    "cells": cells,
                    "direction": direction,
                    "unlisted_score": 0,
                    "expected": [{"cells": expected_turn(cells, len(grid), direction), "score": 1}],
                }
            cells = expected_turn(cells, len(grid), "CW")


if __name__ == "__main__":
    write_jsonl("datasets/01-unobstructed/cases.jsonl", cases())
