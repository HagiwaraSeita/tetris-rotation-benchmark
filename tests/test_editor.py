import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rotation_benchmark.editor import (
    AnswerStore, EditorError, EditorServer, canonical_cells, read_cases, validate_result,
)


CASE = {
    "id": "wall-T",
    "board": ["........"] * 8,
    "piece": "T", "orientation": 1,
    "cells": [[0, 3], [0, 4], [0, 5], [1, 4]],
    "direction": "CCW", "wall": "left", "expected": [],
}
ANSWER = [[0, 4], [1, 3], [1, 4], [2, 4]]


class AnswerStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.source = self.path / "cases.jsonl"
        existing = {**CASE, "id": "original", "unlisted_score": 0,
                    "expected": [{"cells": ANSWER, "score": 1}]}
        self.source.write_text("\n".join(json.dumps(row) for row in [CASE, existing]) + "\n", encoding="utf-8")
        self.original_text = self.source.read_bytes()
        self.store = AnswerStore(self.path)

    def test_save_and_resume_without_source_changes(self):
        saved = self.store.answer("wall-T", ANSWER[::-1])
        self.assertTrue(saved["changed"])
        self.assertEqual(saved["case"]["expected"], [{"cells": ANSWER, "score": None}])
        self.assertEqual(saved["case"]["wall"], "left")
        self.assertEqual(self.source.read_bytes(), self.original_text)
        resumed = AnswerStore(self.path)
        self.assertEqual(resumed.state()["cases"][0], saved["case"])
        self.assertEqual(resumed.state()["cases"][1]["expected"], [{"cells": ANSWER, "score": 1}])
        self.assertFalse(resumed.answer("wall-T", ANSWER)["changed"])

    def test_multiple_answers_undo_and_original_label_protection(self):
        self.store.answer("wall-T", ANSWER)
        self.store.answer("wall-T", None)
        self.assertEqual(len(self.store.state()["cases"][0]["expected"]), 2)
        removed = self.store.answer("wall-T", action="remove-last")
        self.assertEqual(removed["case"]["expected"], [{"cells": ANSWER, "score": None}])
        self.assertFalse(self.store.answer("original", action="remove-last")["changed"])
        self.assertEqual(self.store.state()["cases"][1]["expected"][0]["score"], 1)

    def test_explicit_no_rotation(self):
        self.assertEqual(self.store.answer("wall-T", None)["case"]["expected"], [{"cells": None, "score": None}])

    def test_rejects_wrong_orientation_and_collision(self):
        with self.assertRaisesRegex(EditorError, "orientation"):
            self.store.answer("wall-T", CASE["cells"])
        with self.assertRaisesRegex(EditorError, "collides"):
            self.store.answer("wall-T", [[x - 1, y] for x, y in ANSWER])
        board = CASE["board"].copy()
        board[4] = ".#......"
        with self.assertRaisesRegex(EditorError, "collides"):
            validate_result({**CASE, "board": board}, ANSWER)
        self.assertFalse(self.store.output.exists())

    def test_invalid_cell_type_and_duplicate(self):
        for cells in ([[0, 0]] * 4, [[0, 0], [0, 1], [1.0, 0], [1, 1]], [[0, 0]]):
            with self.assertRaises(EditorError):
                canonical_cells(cells)

    def test_apply_requires_explicit_action_and_creates_backup(self):
        with self.assertRaisesRegex(EditorError, "No edited copy"):
            self.store.apply()
        self.store.answer("wall-T", ANSWER)
        backup = self.store.apply()
        self.assertEqual(backup.read_bytes(), self.original_text)
        self.assertEqual(read_cases(self.source)[0]["expected"], [{"cells": ANSWER, "score": None}])

    def test_migrates_dropped_o_cases_with_backup(self):
        old_o = {**CASE, "id": "old-O", "piece": "O"}
        rows = [CASE, old_o]
        self.source.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
        draft = AnswerStore(self.path)
        draft.answer("wall-T", ANSWER)
        draft.answer("old-O", None)
        previous = draft.output.read_bytes()
        self.source.write_text(json.dumps(CASE) + "\n", encoding="utf-8")
        resumed = AnswerStore(self.path)
        self.assertEqual(resumed.state()["cases"][0]["expected"], [{"cells": ANSWER, "score": None}])
        self.assertEqual(len(resumed.state()["cases"]), 1)
        backups = list(self.path.glob("cases.edited.jsonl.bak.*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), previous)

    def test_migrates_generated_boundary_label_and_preserves_manual_alternative(self):
        self.store.answer("wall-T", None)
        original = self.store.output.read_bytes()
        auto = {"cells": ANSWER, "score": None, "source": "minimum-boundary-shift"}
        cases = read_cases(self.source)
        cases[0]["expected"] = [auto]
        self.source.write_text("\n".join(json.dumps(row) for row in cases) + "\n", encoding="utf-8")
        resumed = AnswerStore(self.path)
        self.assertEqual(resumed.state()["cases"][0]["expected"], [auto, {"cells": None, "score": None}])
        self.assertEqual(resumed.state()["base_counts"], [1, 1])
        backup, = self.path.glob("cases.edited.jsonl.bak.*")
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(AnswerStore(self.path).state()["cases"], resumed.state()["cases"])

    def test_rejects_stale_edited_source(self):
        self.store.answer("wall-T", ANSWER)
        self.source.write_text(self.original_text.decode().replace('"wall": "left"', '"wall": "right"'), encoding="utf-8")
        with self.assertRaisesRegex(EditorError, "incompatible"):
            AnswerStore(self.path)
        with self.assertRaisesRegex(EditorError, "Source dataset changed"):
            self.store.apply()

    def test_local_http_ui_state_save_and_export(self):
        server = EditorServer(("127.0.0.1", 0), self.store)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with urlopen(base + "/", timeout=3) as response:
                self.assertIn("正解配置エディタ", response.read().decode())
            with urlopen(base + "/app.js", timeout=3) as response:
                self.assertIn("onKey", response.read().decode())
            with urlopen(base + "/style.css", timeout=3) as response:
                self.assertEqual(response.headers.get_content_type(), "text/css")
            with urlopen(base + "/api/state", timeout=3) as response:
                state = json.load(response)
                self.assertEqual(state["base_counts"], [0, 1])
                self.assertEqual(len(state["layouts"]["T"]), 4)
            request = Request(base + "/api/answer", method="POST",
                              data=json.dumps({"id": "wall-T", "cells": ANSWER}).encode(),
                              headers={"Content-Type": "application/json", "Origin": base})
            with urlopen(request, timeout=3) as response:
                self.assertTrue(json.load(response)["changed"])
            with urlopen(base + "/api/export", timeout=3) as response:
                content = response.read()
                self.assertEqual(content, self.store.output.read_bytes())
            invalid = Request(base + "/api/answer", method="POST",
                              data=b'{"id":"wall-T","cells":null}',
                              headers={"Content-Type": "application/json", "Origin": "https://example.org"})
            with self.assertRaises(HTTPError) as error:
                urlopen(invalid, timeout=3)
            self.assertEqual(error.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
