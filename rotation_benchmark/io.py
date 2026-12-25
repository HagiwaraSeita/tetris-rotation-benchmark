import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def write_jsonl(relative_path, rows):
    path = ROOT / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as output:
        for row in rows:
            output.write(json.dumps(row, separators=(",", ":")) + "\n")
