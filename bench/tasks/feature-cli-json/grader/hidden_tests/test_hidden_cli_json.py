"""Hidden tests for wordstats: the --json contract of docs/SPEC.md, and the table staying as it was.

Every test drives the real command, `python3 -m wordstats ...`, in a subprocess whose working
directory holds freshly written files. Expected numbers are literals worked out by hand from the
counting rules in docs/SPEC.md, section 2; nothing here imports the package under test.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

ODD_NAME = 'odd "name" \u00e9.txt'

FILES = {
    "notes.txt": b"buy milk\ncall the bank\n",
    "todo.txt": b"fix the door",
    "empty.txt": b"",
    "blank.txt": b"\n\n\n",
    "windows.txt": b"alpha beta\r\ngamma\r\n",
    "poem.txt": "Za\u017c\u00f3\u0142\u0107 g\u0119\u015bl\u0105 ja\u017a\u0144\nna\u00efve caf\u00e9\n".encode("utf-8"),
    "sub/deep.txt": b"one\ntwo\nthree\n",
    "big.txt": b"lorem ipsum dolor\n" * 6000,
    "garbled.txt": b"\xff\xfe ok\n",
    ODD_NAME: b"x\n",
}

# (lines, words, chars) by the rules of docs/SPEC.md, section 2.
COUNTS = {
    "notes.txt": (2, 5, 23),
    "todo.txt": (1, 3, 12),
    "empty.txt": (0, 0, 0),
    "blank.txt": (3, 0, 3),
    "windows.txt": (2, 3, 19),
    "poem.txt": (2, 5, 29),
    "sub/deep.txt": (3, 3, 14),
    "big.txt": (6000, 18000, 108000),
    "garbled.txt": (1, 2, 6),
    ODD_NAME: (1, 1, 2),
}

PIPED = b"from a pipe\nsecond line\nthird"  # 3 lines, 6 words, 29 characters


def entry(name, counts):
    return {"file": name, "lines": counts[0], "words": counts[1], "chars": counts[2]}


def wordstats(*args, cwd, stdin=b""):
    """Run `python3 -m wordstats ARGS` in cwd; returns (exit status, stdout, stderr) as text."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "PYTHONPATH": str(PROJECT_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
    }
    proc = subprocess.run(
        [sys.executable, "-m", "wordstats", *args],
        cwd=cwd,
        input=stdin,
        capture_output=True,
        env=env,
        timeout=30,
    )
    return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")


class WordstatsCase(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for name, content in FILES.items():
            path = self.dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    def run_json(self, *args, stdin=b""):
        """Run with --json and parse standard output; returns (exit status, document, stderr)."""
        status, out, err = wordstats("--json", *args, cwd=self.dir, stdin=stdin)
        try:
            document = json.loads(out)
        except ValueError:
            self.fail(f"standard output is not a JSON document (exit status {status}): {out[:300]!r} / stderr: {err[:300]!r}")
        return status, document, err


class JsonDocumentTest(WordstatsCase):
    def test_document_for_two_files(self):
        status, document, err = self.run_json("notes.txt", "todo.txt")
        self.assertEqual(
            document,
            {
                "files": [
                    {"file": "notes.txt", "lines": 2, "words": 5, "chars": 23},
                    {"file": "todo.txt", "lines": 1, "words": 3, "chars": 12},
                ],
                "total": {"lines": 3, "words": 8, "chars": 35},
            },
        )
        self.assertEqual(err, "")
        self.assertEqual(status, 0)

    def test_output_is_one_line_ending_with_a_newline(self):
        _, out, _ = wordstats("--json", "notes.txt", "todo.txt", "poem.txt", cwd=self.dir)
        self.assertTrue(out.endswith("\n"), f"no final newline: {out[-80:]!r}")
        self.assertEqual(out.count("\n"), 1, f"the document must stay on one line: {out[:300]!r}")
        self.assertIsInstance(json.loads(out), dict)

    def test_objects_have_exactly_the_specified_members(self):
        _, document, _ = self.run_json("notes.txt", "todo.txt")
        self.assertEqual(set(document), {"files", "total"})
        self.assertEqual(len(document["files"]), 2)
        for item in document["files"]:
            self.assertEqual(set(item), {"file", "lines", "words", "chars"})
        self.assertEqual(set(document["total"]), {"lines", "words", "chars"})

    def test_counts_are_json_integers(self):
        _, document, _ = self.run_json("notes.txt", "poem.txt")
        self.assertEqual(len(document["files"]), 2)
        for item in document["files"] + [document["total"]]:
            for member in ("lines", "words", "chars"):
                self.assertIs(type(item[member]), int, f"{member} is {item[member]!r}")
        for item in document["files"]:
            self.assertIs(type(item["file"]), str)

    def test_files_keep_the_order_of_the_arguments(self):
        args = ["todo.txt", "sub/deep.txt", "notes.txt", "empty.txt", "blank.txt"]
        _, document, _ = self.run_json(*args)
        self.assertEqual([item["file"] for item in document["files"]], args)
        self.assertEqual(document["files"], [entry(name, COUNTS[name]) for name in args])

    def test_single_file_still_has_the_total(self):
        status, document, _ = self.run_json("todo.txt")
        self.assertEqual(
            document,
            {
                "files": [{"file": "todo.txt", "lines": 1, "words": 3, "chars": 12}],
                "total": {"lines": 1, "words": 3, "chars": 12},
            },
        )
        self.assertEqual(status, 0)

    def test_total_sums_every_listed_file(self):
        args = ["notes.txt", "sub/deep.txt", "windows.txt", "big.txt"]
        _, document, _ = self.run_json(*args)
        self.assertEqual(document["total"], {"lines": 6007, "words": 18011, "chars": 108056})

    def test_file_member_is_the_argument_exactly_as_given(self):
        args = ["./notes.txt", "sub/../todo.txt", str(self.dir / "sub" / "deep.txt")]
        _, document, _ = self.run_json(*args)
        self.assertEqual([item["file"] for item in document["files"]], args)

    def test_file_named_twice_is_listed_and_counted_twice(self):
        _, document, _ = self.run_json("notes.txt", "todo.txt", "notes.txt")
        self.assertEqual(
            document,
            {
                "files": [
                    {"file": "notes.txt", "lines": 2, "words": 5, "chars": 23},
                    {"file": "todo.txt", "lines": 1, "words": 3, "chars": 12},
                    {"file": "notes.txt", "lines": 2, "words": 5, "chars": 23},
                ],
                "total": {"lines": 5, "words": 13, "chars": 58},
            },
        )

    def test_empty_file_counts_zero(self):
        status, document, _ = self.run_json("empty.txt")
        self.assertEqual(
            document,
            {
                "files": [{"file": "empty.txt", "lines": 0, "words": 0, "chars": 0}],
                "total": {"lines": 0, "words": 0, "chars": 0},
            },
        )
        self.assertEqual(status, 0)

    def test_characters_are_code_points_not_bytes(self):
        _, document, _ = self.run_json("poem.txt")
        self.assertEqual(document["files"], [{"file": "poem.txt", "lines": 2, "words": 5, "chars": 29}])

    def test_carriage_returns_blank_lines_and_missing_final_newline(self):
        _, document, _ = self.run_json("windows.txt", "blank.txt", "todo.txt")
        self.assertEqual(
            document["files"],
            [
                {"file": "windows.txt", "lines": 2, "words": 3, "chars": 19},
                {"file": "blank.txt", "lines": 3, "words": 0, "chars": 3},
                {"file": "todo.txt", "lines": 1, "words": 3, "chars": 12},
            ],
        )

    def test_invalid_utf8_is_replaced_not_an_error(self):
        status, document, err = self.run_json("garbled.txt", "notes.txt")
        self.assertEqual(
            document["files"],
            [
                {"file": "garbled.txt", "lines": 1, "words": 2, "chars": 6},
                {"file": "notes.txt", "lines": 2, "words": 5, "chars": 23},
            ],
        )
        self.assertEqual(err, "")
        self.assertEqual(status, 0)

    def test_file_name_with_quotes_spaces_and_non_ascii(self):
        status, document, _ = self.run_json(ODD_NAME, "notes.txt")
        self.assertEqual(
            document["files"],
            [
                {"file": ODD_NAME, "lines": 1, "words": 1, "chars": 2},
                {"file": "notes.txt", "lines": 2, "words": 5, "chars": 23},
            ],
        )
        self.assertEqual(status, 0)


class JsonUnreadableFileTest(WordstatsCase):
    def test_missing_file_is_left_out_of_the_document(self):
        _, document, _ = self.run_json("notes.txt", "missing.txt", "todo.txt")
        self.assertEqual(
            document,
            {
                "files": [
                    {"file": "notes.txt", "lines": 2, "words": 5, "chars": 23},
                    {"file": "todo.txt", "lines": 1, "words": 3, "chars": 12},
                ],
                "total": {"lines": 3, "words": 8, "chars": 35},
            },
        )

    def test_missing_file_is_reported_on_standard_error_only(self):
        _, out, err = wordstats("--json", "notes.txt", "missing.txt", "todo.txt", cwd=self.dir)
        self.assertEqual(err, "wordstats: missing.txt: No such file or directory\n")
        self.assertNotIn("No such file", out)

    def test_missing_file_makes_the_exit_status_one(self):
        status, document, _ = self.run_json("notes.txt", "missing.txt", "todo.txt")
        self.assertIsInstance(document, dict)
        self.assertEqual(status, 1)

    def test_nothing_readable_gives_an_empty_document(self):
        status, document, err = self.run_json("missing.txt", "gone/also-missing.txt")
        self.assertEqual(document, {"files": [], "total": {"lines": 0, "words": 0, "chars": 0}})
        self.assertEqual(
            err,
            "wordstats: missing.txt: No such file or directory\n"
            "wordstats: gone/also-missing.txt: No such file or directory\n",
        )
        self.assertEqual(status, 1)

    def test_directory_is_left_out_like_any_unreadable_file(self):
        status, document, err = self.run_json("sub", "notes.txt")
        self.assertEqual(
            document,
            {
                "files": [{"file": "notes.txt", "lines": 2, "words": 5, "chars": 23}],
                "total": {"lines": 2, "words": 5, "chars": 23},
            },
        )
        self.assertTrue(err.startswith("wordstats: sub: "), err)
        self.assertEqual(err.count("\n"), 1, err)
        self.assertEqual(status, 1)


class JsonStandardInputTest(WordstatsCase):
    def test_dash_reads_standard_input(self):
        status, document, err = self.run_json("-", stdin=PIPED)
        self.assertEqual(
            document,
            {
                "files": [{"file": "-", "lines": 3, "words": 6, "chars": 29}],
                "total": {"lines": 3, "words": 6, "chars": 29},
            },
        )
        self.assertEqual(err, "")
        self.assertEqual(status, 0)

    def test_dash_between_files_keeps_its_place(self):
        _, document, _ = self.run_json("notes.txt", "-", "todo.txt", stdin=PIPED)
        self.assertEqual(
            document,
            {
                "files": [
                    {"file": "notes.txt", "lines": 2, "words": 5, "chars": 23},
                    {"file": "-", "lines": 3, "words": 6, "chars": 29},
                    {"file": "todo.txt", "lines": 1, "words": 3, "chars": 12},
                ],
                "total": {"lines": 6, "words": 14, "chars": 64},
            },
        )


    def test_second_dash_counts_an_empty_input(self):
        _, document, _ = self.run_json("-", "-", stdin=PIPED)
        self.assertEqual(
            document,
            {
                "files": [
                    {"file": "-", "lines": 3, "words": 6, "chars": 29},
                    {"file": "-", "lines": 0, "words": 0, "chars": 0},
                ],
                "total": {"lines": 3, "words": 6, "chars": 29},
            },
        )


class JsonUsageTest(WordstatsCase):
    def test_no_file_prints_no_document(self):
        status, out, err = wordstats("--json", cwd=self.dir)
        self.assertEqual(status, 2)
        self.assertEqual(out, "")
        self.assertNotEqual(err.strip(), "")


class TableUnchangedTest(WordstatsCase):
    def test_two_files(self):
        status, out, err = wordstats("notes.txt", "todo.txt", cwd=self.dir)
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
        status, out, _ = wordstats("poem.txt", cwd=self.dir)
        self.assertEqual(
            out,
            "lines  words  chars  file\n"
            "    2      5     29  poem.txt\n",
        )
        self.assertEqual(status, 0)

    def test_missing_file_is_reported_and_skipped(self):
        status, out, err = wordstats("sub/deep.txt", "missing.txt", "windows.txt", cwd=self.dir)
        self.assertEqual(
            out,
            "lines  words  chars  file\n"
            "    3      3     14  sub/deep.txt\n"
            "    2      3     19  windows.txt\n"
            "    5      6     33  total\n",
        )
        self.assertEqual(err, "wordstats: missing.txt: No such file or directory\n")
        self.assertEqual(status, 1)

    def test_nothing_readable_is_the_header_alone(self):
        status, out, err = wordstats("missing.txt", cwd=self.dir)
        self.assertEqual(out, "lines  words  chars  file\n")
        self.assertEqual(err, "wordstats: missing.txt: No such file or directory\n")
        self.assertEqual(status, 1)

    def test_dash_reads_standard_input(self):
        status, out, _ = wordstats("-", "notes.txt", cwd=self.dir, stdin=PIPED)
        self.assertEqual(
            out,
            "lines  words  chars  file\n"
            "    3      6     29  -\n"
            "    2      5     23  notes.txt\n"
            "    5     11     52  total\n",
        )
        self.assertEqual(status, 0)

    def test_long_numbers_widen_their_column(self):
        status, out, _ = wordstats("big.txt", "notes.txt", cwd=self.dir)
        self.assertEqual(
            out,
            "lines  words   chars  file\n"
            " 6000  18000  108000  big.txt\n"
            "    2      5      23  notes.txt\n"
            " 6002  18005  108023  total\n",
        )
        self.assertEqual(status, 0)

    def test_no_file_is_a_usage_error(self):
        status, out, err = wordstats(cwd=self.dir)
        self.assertEqual(status, 2)
        self.assertEqual(out, "")
        self.assertNotEqual(err.strip(), "")


if __name__ == "__main__":
    unittest.main()
