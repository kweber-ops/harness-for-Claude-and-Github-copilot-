"""Sections 1 to 3 of docs/FORMAT.md still hold, and the example in section 6 parses as documented."""

import tempfile
import unittest
from pathlib import Path

from kvconf import ConfigError, load, parse

EXAMPLE = (
    "# Settings for the demo service\n"
    'name = "Demo service"       # shown in the page title\n'
    "host = example.org\n"
    "port = 8080                 # the default\n"
    "\n"
    'motd = "Welcome!  # not a comment"\n'
    'path = "C:\\\\services\\\\demo"\n'
    "tag = build#7\n"
)
EXAMPLE_ENTRIES = {
    "name": "Demo service",
    "host": "example.org",
    "port": "8080",
    "motd": "Welcome!  # not a comment",
    "path": "C:\\services\\demo",
    "tag": "build#7",
}


class ExampleTest(unittest.TestCase):
    def test_example_from_the_format_document(self):
        self.assertEqual(parse(EXAMPLE), EXAMPLE_ENTRIES)

    def test_load_reads_the_example_from_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "demo.conf"
            path.write_text(EXAMPLE, encoding="utf-8")
            self.assertEqual(load(path), EXAMPLE_ENTRIES)
            self.assertEqual(load(str(path)), EXAMPLE_ENTRIES)


class EntriesStillWorkTest(unittest.TestCase):
    def test_plain_entries(self):
        self.assertEqual(parse("user = alice\nshell = /bin/sh\n"), {"user": "alice", "shell": "/bin/sh"})

    def test_whitespace_around_key_and_value_is_ignored(self):
        self.assertEqual(parse("\t user \t=\t alice smith \t\n"), {"user": "alice smith"})

    def test_blank_lines_are_ignored(self):
        self.assertEqual(parse("\nuser = alice\n\n \t \nshell = /bin/sh\n"), {"user": "alice", "shell": "/bin/sh"})

    def test_line_is_split_at_the_first_equals_sign(self):
        self.assertEqual(parse("filter = status==open\n"), {"filter": "status==open"})

    def test_empty_values(self):
        self.assertEqual(parse("first =\nsecond =   \nthird = x\n"), {"first": "", "second": "", "third": "x"})

    def test_key_characters(self):
        self.assertEqual(parse("_a.b-c_9 = v\nKey2 = w\n"), {"_a.b-c_9": "v", "Key2": "w"})

    def test_values_stay_strings(self):
        self.assertEqual(parse("port = 8080\ndebug = true\n"), {"port": "8080", "debug": "true"})

    def test_empty_text(self):
        self.assertEqual(parse(""), {})
        self.assertEqual(parse("\n\n"), {})


class ErrorsStillWorkTest(unittest.TestCase):
    def assert_error_on_line(self, text, line):
        with self.assertRaises(ConfigError) as caught:
            parse(text)
        self.assertEqual(caught.exception.line, line)

    def test_line_without_equals_sign(self):
        self.assert_error_on_line("user = alice\n\nno equals sign here\n", 3)

    def test_empty_key(self):
        self.assert_error_on_line("user = alice\n = value\n", 2)

    def test_invalid_keys(self):
        self.assert_error_on_line("two words = x\n", 1)
        self.assert_error_on_line("9lives = x\n", 1)
        self.assert_error_on_line("-dash = x\n", 1)

    def test_duplicate_key(self):
        self.assert_error_on_line("user = alice\nshell = /bin/sh\nuser = bob\n", 3)

    def test_first_invalid_line_is_reported(self):
        self.assert_error_on_line("user = alice\nbroken\nalso broken\n", 2)

    def test_config_error_is_a_value_error(self):
        self.assertTrue(issubclass(ConfigError, ValueError))
        with self.assertRaises(ValueError):
            parse("broken")


if __name__ == "__main__":
    unittest.main()
