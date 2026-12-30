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


class CommandLineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "notes.txt").write_bytes(b"buy milk\ncall the bank\n")
        (self.dir / "todo.txt").write_bytes(b"fix the door")

    def test_table_for_two_files(self):
        status, out, err = run_wordstats("notes.txt", "todo.txt", cwd=self.dir)
        self.assertEqual(
            out,
            "lines  words  chars  file\n"
            "    2      5     23  notes.txt\n"
            "    1      3     12  todo.txt\n"
            "    3      8     35  total\n",
        )
        self.assertEqual(err, "")
        self.assertEqual(status, 0)

    def test_single_file_has_no_total_row(self):
        status, out, _ = run_wordstats("todo.txt", cwd=self.dir)
        self.assertEqual(
            out,
            "lines  words  chars  file\n"
            "    1      3     12  todo.txt\n",
        )
        self.assertEqual(status, 0)

    def test_missing_file_is_reported_and_skipped(self):
        status, out, err = run_wordstats("notes.txt", "missing.txt", cwd=self.dir)
        self.assertEqual(
            out,
            "lines  words  chars  file\n"
            "    2      5     23  notes.txt\n",
        )
        self.assertEqual(err, "wordstats: missing.txt: No such file or directory\n")
        self.assertEqual(status, 1)

    def test_dash_reads_standard_input(self):
        status, out, _ = run_wordstats("-", cwd=self.dir, stdin=b"one two\nthree\n")
        self.assertEqual(
            out,
            "lines  words  chars  file\n"
            "    2      3     14  -\n",
        )
        self.assertEqual(status, 0)

    def test_no_files_is_a_usage_error(self):
        status, out, err = run_wordstats(cwd=self.dir)
        self.assertEqual(status, 2)
        self.assertEqual(out, "")
        self.assertIn("usage", err)


if __name__ == "__main__":
    unittest.main()
