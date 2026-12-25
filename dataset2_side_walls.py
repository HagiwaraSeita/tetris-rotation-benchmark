"""Generate empty-board quarter turns that require a kick off a side wall."""

from dataset1 import cases
from rotation_benchmark.io import write_jsonl
from rotation_benchmark.rules import rotate

DATASET = "02-side-walls"


def wall_cases():
    for case in cases():
        board = case["board"]
        width = len(board[0])
        for wall in ("left", "right"):
            columns = [x for x, _ in case["cells"]]
            dx = -min(columns) if wall == "left" else width - 1 - max(columns)
            cells = [(x + dx, y) for x, y in case["cells"]]
            basic = [(x + dx, y) for x, y in case["expected"][0]["cells"]]
            hits_wall = (min(x for x, _ in basic) < 0 if wall == "left"
                         else max(x for x, _ in basic) >= width)
            if not hits_wall:
                continue

            wall_case = {
                "id": case["id"].replace("D1-", f"D2-{wall}-", 1),
                "board": board,
                "piece": case["piece"],
                "orientation": case["orientation"],
                "cells": cells,
                "direction": case["direction"],
                "wall": wall,
                "unlisted_score": 0,
            }
            expected, kick = rotate(wall_case, "srs")
            padded_case = {
                **wall_case,
                "board": [board[0], *board, board[0]],
                "cells": [(x, y + 1) for x, y in cells],
            }
            padded_expected, padded_kick = rotate(padded_case, "srs")
            if (expected is None or kick == [0, 0] or padded_kick != kick
                    or [(x, y - 1) for x, y in padded_expected] != expected):
                raise ValueError(f"{wall_case['id']}: expected a side-wall kick independent of height")
            wall_case["expected"] = [{"cells": expected, "score": 1}]
            yield wall_case


if __name__ == "__main__":
    write_jsonl(f"datasets/{DATASET}/cases.jsonl", wall_cases())
