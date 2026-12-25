"""Keyboard-first, local browser editor for manually labelled rotation cases."""

import argparse
import copy
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
from urllib.parse import urlsplit
import webbrowser

from rotation_benchmark.geometry import DIRECTIONS, SPAWN, states
from rotation_benchmark.io import ROOT

ASSETS = Path(__file__).with_name("editor_assets")
# Additional input spellings are accepted by the editor for future datasets.
TURN_DELTAS = {**DIRECTIONS, "180": 2, "180°": 2, "180deg": 2}
LAYOUTS = {
    piece: [
        [[x, y] for y, row in enumerate(grid) for x, cell in enumerate(row) if cell != "."]
        for grid in states(shape)
    ]
    for piece, shape in SPAWN.items()
}


class EditorError(ValueError):
    """Input cannot be labelled safely."""


def read_cases(path):
    rows = []
    seen = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise EditorError(f"{path.name}:{line_number}: invalid case ID")
        if row["id"] in seen:
            raise EditorError(f"Duplicate case ID: {row['id']}")
        seen.add(row["id"])
        expected = row.get("expected", [])
        if not isinstance(expected, list) or any(
            not isinstance(label, dict) or "cells" not in label for label in expected
        ):
            raise EditorError(f"{row['id']}: invalid expected labels")
        rows.append(row)
    if not rows:
        raise EditorError(f"{path.name} has no cases")
    return rows


def canonical_cells(cells):
    """Return sorted integer cell pairs, or None for explicit non-rotation."""
    if cells is None:
        return None
    if not isinstance(cells, (list, tuple)) or len(cells) != 4:
        raise EditorError("A rotation result must have four cells, or null for no rotation")
    if any(
        not isinstance(cell, (list, tuple)) or len(cell) != 2
        or any(type(value) is not int for value in cell)
        for cell in cells
    ):
        raise EditorError("Cells must be integer [x, y] pairs")
    result = sorted([list(cell) for cell in cells])
    if len({tuple(cell) for cell in result}) != 4:
        raise EditorError("Cells must not overlap each other")
    return result


def normalized(cells):
    min_x = min(x for x, _ in cells)
    min_y = min(y for _, y in cells)
    return sorted([x - min_x, y - min_y] for x, y in cells)


def validate_result(case, cells):
    result = canonical_cells(cells)
    if result is None:
        return None
    try:
        target = (case["orientation"] + TURN_DELTAS[case["direction"]]) % 4
        expected_shape = LAYOUTS[case["piece"]][target]
        board = case["board"]
    except (KeyError, TypeError) as error:
        raise EditorError("Case has an unsupported rotation direction or invalid geometry") from error
    if normalized(result) != normalized(expected_shape):
        raise EditorError("The answer must have the orientation requested by the case")
    for x, y in result:
        if not (0 <= y < len(board) and 0 <= x < len(board[y])) or board[y][x] != ".":
            raise EditorError("The answer collides with the wall or an occupied cell")
    return result


def atomic_write(path, rows):
    """Never leave a partially written JSONL when a save is interrupted."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def immutable_case(case):
    return {key: value for key, value in case.items() if key != "expected"}


class AnswerStore:
    def __init__(self, dataset_dir):
        self.dataset_dir = Path(dataset_dir)
        self.source = self.dataset_dir / "cases.jsonl"
        self.output = self.dataset_dir / "cases.edited.jsonl"
        self.original = read_cases(self.source)
        self.rows = read_cases(self.output) if self.output.exists() else copy.deepcopy(self.original)
        if self.output.exists():
            self._migrate_compatible_draft()
        self._validate_edited_copy()
        self.index = {case["id"]: i for i, case in enumerate(self.original)}
        self.lock = threading.Lock()

    def _migrate_compatible_draft(self):
        """Preserve manual answers when the benchmark drops O or adds boundary labels.

        Migrate only identical remaining inputs. A complete old draft is backed
        up before writing; unknown changes and scored conflicts are rejected.
        """
        source_ids = {row["id"] for row in self.original}
        extras = [row for row in self.rows if row["id"] not in source_ids]
        if any(row.get("piece") != "O" for row in extras):
            return
        retained = copy.deepcopy([row for row in self.rows if row["id"] in source_ids])
        if len(retained) != len(self.original):
            return
        changed = bool(extras)
        for source, edited in zip(self.original, retained):
            if immutable_case(source) != immutable_case(edited):
                return
            expected = source.get("expected", [])
            old_labels = edited.get("expected", [])
            if old_labels[:len(expected)] == expected:
                continue
            if not expected or any(label.get("source") != "minimum-boundary-shift" for label in expected):
                return
            combined = copy.deepcopy(expected)
            for label in old_labels:
                duplicate = next((prior for prior in combined if canonical_cells(prior["cells"]) == canonical_cells(label["cells"])), None)
                if duplicate is None:
                    combined.append(label)
                elif label.get("score") is not None and label.get("score") != duplicate.get("score"):
                    return
            edited["expected"] = combined
            changed = True
        if not changed:
            return
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup = self.output.with_name(f"{self.output.name}.bak.{stamp}")
        shutil.copy2(self.output, backup)
        atomic_write(self.output, retained)
        self.rows = retained

    def _validate_edited_copy(self):
        if len(self.original) != len(self.rows):
            raise EditorError("Edited copy does not match the current dataset; preserve or rename it first")
        for source, edited in zip(self.original, self.rows):
            if immutable_case(source) != immutable_case(edited):
                raise EditorError(f"Edited copy has incompatible input: {source['id']}")
            original_labels = source.get("expected", [])
            labels = edited.get("expected", [])
            if labels[:len(original_labels)] != original_labels:
                raise EditorError(f"Edited copy does not preserve original labels: {source['id']}")

    def state(self):
        with self.lock:
            return {
                "dataset": self.dataset_dir.name,
                "cases": copy.deepcopy(self.rows),
                "base_counts": [len(row.get("expected", [])) for row in self.original],
                "edited_exists": self.output.exists(),
                "output": self.output.name,
                "layouts": LAYOUTS,
                "directions": TURN_DELTAS,
            }

    def _persist_case(self, index, updated):
        previous = self.rows[index]
        self.rows[index] = updated
        try:
            atomic_write(self.output, self.rows)
        except BaseException:
            self.rows[index] = previous
            raise

    def answer(self, case_id, cells=None, action="append"):
        with self.lock:
            if case_id not in self.index:
                raise EditorError("Unknown case ID")
            index = self.index[case_id]
            row = copy.deepcopy(self.rows[index])
            labels = row.setdefault("expected", [])
            changed = False
            if action == "append":
                candidate = validate_result(row, cells)
                if not any(canonical_cells(label["cells"]) == candidate for label in labels):
                    labels.append({"cells": candidate, "score": None})
                    changed = True
            elif action == "remove-last":
                # Original labels (including their scores) are never erased by the editor.
                base_count = len(self.original[index].get("expected", []))
                if len(labels) > base_count:
                    labels.pop()
                    changed = True
            else:
                raise EditorError("Unknown action")
            if changed:
                self._persist_case(index, row)
            return {
                "case": copy.deepcopy(row),
                "changed": changed,
                "edited_exists": self.output.exists(),
            }

    def export(self):
        with self.lock:
            return "".join(
                json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                for row in self.rows
            ).encode("utf-8")

    def apply(self):
        """Explicitly replace the benchmark input, retaining a dated backup."""
        with self.lock:
            if not self.output.exists():
                raise EditorError("No edited copy exists yet")
            # Recheck the current input, in case another process changed it.
            if read_cases(self.source) != self.original:
                raise EditorError("Source dataset changed after it was opened; no files were overwritten")
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            backup = self.source.with_name(f"{self.source.name}.bak.{stamp}")
            shutil.copy2(self.source, backup)
            atomic_write(self.source, self.rows)
            return backup


class EditorServer(ThreadingHTTPServer):
    def __init__(self, server_address, store):
        self.store = store
        super().__init__(server_address, EditorHandler)


class EditorHandler(BaseHTTPRequestHandler):
    # Only these files are served; the source tree is never exposed over HTTP.
    STATIC = {
        "/": ("index.html", "text/html; charset=utf-8"),
        "/app.js": ("app.js", "application/javascript; charset=utf-8"),
        "/style.css": ("style.css", "text/css; charset=utf-8"),
    }

    def log_message(self, format, *args):
        pass

    def send_body(self, body, media_type, status=200, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, document, status=200):
        self.send_body(json.dumps(document, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8", status)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in self.STATIC:
            filename, media = self.STATIC[path]
            self.send_body((ASSETS / filename).read_bytes(), media)
        elif path == "/api/state":
            self.send_json(self.server.store.state())
        elif path == "/api/export":
            self.send_body(self.server.store.export(), "application/x-ndjson; charset=utf-8",
                           headers=(("Content-Disposition", 'attachment; filename="cases.edited.jsonl"'),))
        else:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/answer":
            self.send_json({"error": "Not found"}, 404)
            return
        # Only accept JSON from the local UI; reject cross-origin web pages.
        origin = self.headers.get("Origin")
        port = self.server.server_address[1]
        if origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            self.send_json({"error": "Invalid origin"}, 403)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json({"error": "Expected JSON"}, 415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise EditorError("Invalid request length")
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict) or not isinstance(request.get("id"), str):
                raise EditorError("Missing case ID")
            action = request.get("action", "append")
            if action == "append" and "cells" not in request:
                raise EditorError("Missing answer cells")
            result = self.server.store.answer(request["id"], request.get("cells"), action)
            self.send_json(result)
        except (EditorError, ValueError, TypeError) as error:
            self.send_json({"error": str(error)}, 400)
        except OSError as error:
            self.send_json({"error": f"Could not save: {error.strerror or error}"}, 500)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", nargs="?", default="02-walls", help="dataset directory name")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser automatically")
    parser.add_argument("--apply", action="store_true", help="apply saved labels to cases.jsonl with a backup, then exit")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.dataset):
        parser.error("Invalid dataset name")
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535")
    try:
        store = AnswerStore(ROOT / "datasets" / args.dataset)
        if args.apply:
            backup = store.apply()
            print(f"Applied: {store.source.relative_to(ROOT)}\nBackup: {backup.relative_to(ROOT)}")
            return
        server = EditorServer(("127.0.0.1", args.port), store)
    except (OSError, EditorError, ValueError) as error:
        parser.exit(1, f"Editor: {error}\n")
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Rotation answer editor: {url}\nDataset: {args.dataset}\nSave to: {store.output.relative_to(ROOT)}\nCtrl+C to stop", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
