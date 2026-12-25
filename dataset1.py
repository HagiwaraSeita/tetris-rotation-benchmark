"""Generate and evaluate unobstructed quarter turns on an empty board."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIZE = 8
ANCHOR = (2, 2)
SPAWN = {
    "I": ("....", "IIII", "....", "...."),
    "J": ("J..", "JJJ", "..."),
    "L": ("..L", "LLL", "..."),
    "O": ("OO", "OO"),
    "S": (".SS", "SS.", "..."),
    "T": (".T.", "TTT", "..."),
    "Z": ("ZZ.", ".ZZ", "..."),
}
DIRECTIONS = {"CW": 1, "CCW": -1}


def occupied(grid):
    return sorted(
        (ANCHOR[0] + x, ANCHOR[1] + y)
        for y, row in enumerate(grid)
        for x, cell in enumerate(row)
        if cell != "."
    )


def states(grid):
    layouts = [grid]
    for _ in range(3):
        layouts.append(tuple("".join(column) for column in zip(*layouts[-1][::-1])))
    return layouts


def srs_basic_turn(case):
    """Try the zero-offset SRS candidate. Blocked turns are outside dataset 1."""
    grid = SPAWN[case["piece"]]
    orientation = (case["orientation"] + DIRECTIONS[case["direction"]]) % 4
    candidate = occupied(states(grid)[orientation])
    board = case["board"]
    if any(
        not (0 <= y < len(board) and 0 <= x < len(board[y]))
        or board[y][x] != "."
        for x, y in candidate
    ):
        raise ValueError(f"{case['id']}: would require an SRS kick")
    return candidate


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
                    "expected": [{"cells": expected_turn(cells, len(grid), direction), "score": 1}],
                }
            cells = expected_turn(cells, len(grid), "CW")


def write_jsonl(relative_path, rows):
    path = ROOT / relative_path
    with path.open("w", encoding="utf-8") as output:
        for row in rows:
            output.write(json.dumps(row, separators=(",", ":")) + "\n")


def main():
    dataset = list(cases())
    results = []
    for case in dataset:
        actual = srs_basic_turn(case)
        expected = case["expected"][0]
        results.append({
            "id": case["id"],
            "cells": actual,
            "kick": [0, 0],
            "score": expected["score"] if actual == expected["cells"] else 0,
        })
    passed = sum(row["score"] for row in results)
    write_jsonl("data/dataset1.jsonl", dataset)
    write_jsonl("results/dataset1-srs.jsonl", results)
    print(f"SRS: {passed}/{len(dataset)}")
    if passed != len(dataset):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
