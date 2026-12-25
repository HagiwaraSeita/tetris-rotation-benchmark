import argparse
import json

from rotation_benchmark.io import ROOT, write_jsonl
from rotation_benchmark.rules import RULES, rotate, supports_direction


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", nargs="?", default="01-unobstructed")
    parser.add_argument("--rule", choices=RULES, action="append")
    args = parser.parse_args()

    path = ROOT / "datasets" / args.dataset / "cases.jsonl"
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    for rule in args.rule or RULES:
        rows = []
        matched = labeled = 0
        for case in cases:
            if not supports_direction(rule, case["direction"]):
                rows.append({"id": case["id"], "status": "unsupported",
                             "cells": None, "kick": None, "score": None})
                continue
            cells, kick = rotate(case, rule)
            actual = [list(cell) for cell in cells] if cells is not None else None
            matching = [label for label in case["expected"]
                        if (sorted(label["cells"]) if label["cells"] is not None else None) == actual]
            if case["expected"]:
                labeled += 1
                matched += bool(matching)
            score = matching[0]["score"] if matching else case.get("unlisted_score")
            rows.append({"id": case["id"], "cells": actual, "kick": kick, "score": score})
        write_jsonl(f"results/{args.dataset}/{rule}.jsonl", rows)
        scored = [row["score"] for row in rows if row["score"] is not None]
        mean = f"{sum(scored) / len(scored):.3f}" if scored else "n/a"
        unsupported = sum(row.get("status") == "unsupported" for row in rows)
        match = f"{matched}/{labeled} ({100 * matched / labeled:.1f}%)" if labeled else "n/a"
        print(f"{rule}: mean {mean}, scored {len(scored)}/{len(rows)}, unsupported {unsupported}, match {match}")


if __name__ == "__main__":
    main()
