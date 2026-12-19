"""Local, deterministic review. No provider or microphone required."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cutnotes_core.cli import main


class NoteReviewTests(unittest.TestCase):
    def review(self, *args, success=True, text=None):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "edit notes.txt"
            original = text or ("Overall note: hold the opening.\n[02:00] Trim this. Keep that laugh.\n"
                                "[14:58–16:00] Move the title.\n[15:00] Cut to black.")
            source.write_text(original)
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["review", str(source), "--json", *args])
            self.assertEqual(code == 0, success, err.getvalue())
            self.assertEqual(source.read_text(), original)
            self.assertEqual(list(source.parent.iterdir()), [source])
            payload = json.loads(out.getvalue() if success else err.getvalue())
            self.assertEqual(payload["schema_version"], "cutnotes.review.v1" if success else "cutnotes.error.v1")
            return payload

    def test_window_includes_inherited_times_and_excludes_end(self):
        rows = self.review("--minutes", "0", "15")["lines"]
        self.assertEqual(len(rows), 3)
        self.assertIn("02:00", rows[1])
        self.assertIn("laugh", rows[1])
        self.assertIn("title", rows[2])

    def test_spanning_range_and_separate_points(self):
        rows = self.review("--minutes", "10", "12",
                           text="[01:00–19:00] Range.\n[02:00] and [20:00] Other.")["lines"]
        self.assertEqual(len(rows), 1)
        self.assertIn("Range", rows[0])

    def test_untimed_and_empty(self):
        self.assertEqual(self.review("--untimed")["lines"], ["Overall note: hold the opening."])
        self.assertEqual(self.review("--minutes", "25", "28")["lines"], [])

    def test_invalid_window(self):
        for start, end in [("-1", "4"), ("4", "4"), ("4", "3")]:
            self.review("--minutes", start, end, success=False)
