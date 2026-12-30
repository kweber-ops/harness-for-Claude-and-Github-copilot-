import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_wordstats(*args, cwd, stdin=b""):
    """Run `python3 -m wordstats ARGS` in cwd; returns (exit status, stdout, stderr)."""
    env = dict(os.environ, PYTHONPATH=str(PROJECT_ROOT))
    proc = subprocess.run(
        [sys.executable, "-m", "wordstats", *args],
        cwd=cwd,
        input=stdin,
        capture_output=True,
        env=env,
        timeout=30,
    )
    return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")


class JsonOutputTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "notes.txt").write_bytes(b"buy milk\ncall the bank\n")
        (self.dir / "todo.txt").write_bytes(b"fix the door")

    def test_document_for_two_files(self):
        status, out, err = run_wordstats("--json", "notes.txt", "todo.txt", cwd=self.dir)
        self.assertEqual(
            json.loads(out),
            {
                "files": [
                    {"file": "notes.txt", "lines": 2, "words": 5, "chars": 23},
                    {"file": "todo.txt", "lines": 1, "words": 3, "chars": 12},
                ],
                "total": {"lines": 3, "words": 8, "chars": 35},
            },
        )
        self.assertEqual(out.count("\n"), 1)
        self.assertTrue(out.endswith("\n"))
        self.assertEqual(err, "")
        self.assertEqual(status, 0)

    def test_single_file_still_has_a_total(self):
        _, out, _ = run_wordstats("--json", "todo.txt", cwd=self.dir)
        self.assertEqual(json.loads(out)["total"], {"lines": 1, "words": 3, "chars": 12})

    def test_unreadable_file_is_left_out(self):
        status, out, err = run_wordstats("--json", "missing.txt", "todo.txt", cwd=self.dir)
        document = json.loads(out)
        self.assertEqual([entry["file"] for entry in document["files"]], ["todo.txt"])
        self.assertEqual(document["total"], {"lines": 1, "words": 3, "chars": 12})
        self.assertEqual(err, "wordstats: missing.txt: No such file or directory\n")
        self.assertEqual(status, 1)

    def test_nothing_readable_gives_an_empty_document(self):
        status, out, _ = run_wordstats("--json", "missing.txt", cwd=self.dir)
        self.assertEqual(json.loads(out), {"files": [], "total": {"lines": 0, "words": 0, "chars": 0}})
        self.assertEqual(status, 1)

    def test_dash_is_standard_input(self):
        _, out, _ = run_wordstats("--json", "-", cwd=self.dir, stdin=b"one two\nthree\n")
        self.assertEqual(json.loads(out)["files"], [{"file": "-", "lines": 2, "words": 3, "chars": 14}])

    def test_no_files_prints_no_document(self):
        status, out, err = run_wordstats("--json", cwd=self.dir)
        self.assertEqual(status, 2)
        self.assertEqual(out, "")
        self.assertIn("usage", err)


if __name__ == "__main__":
    unittest.main()
