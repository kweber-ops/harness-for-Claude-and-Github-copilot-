import tempfile
import unittest
from pathlib import Path

from kvconf import ConfigError, load, parse


class ParseTest(unittest.TestCase):
    def test_entries(self):
        self.assertEqual(
            parse("host = example.org\nport = 8080\n"),
            {"host": "example.org", "port": "8080"},
        )

    def test_whitespace_around_key_and_value_is_ignored(self):
        self.assertEqual(
            parse("  name\t=   demo service  \n"), {"name": "demo service"}
        )

    def test_no_whitespace_is_needed(self):
        self.assertEqual(parse("a=1\nb=2"), {"a": "1", "b": "2"})

    def test_blank_lines_are_ignored(self):
        self.assertEqual(parse("\n\na = 1\n   \n\t\nb = 2\n\n"), {"a": "1", "b": "2"})

    def test_line_is_split_at_the_first_equals_sign(self):
        self.assertEqual(parse("query = a=b=c\n"), {"query": "a=b=c"})

    def test_value_may_be_empty(self):
        self.assertEqual(parse("name =\nother = x\n"), {"name": "", "other": "x"})

    def test_keys_may_contain_dots_hyphens_and_underscores(self):
        self.assertEqual(
            parse("db.host = a\nlog-level = b\n_private = c\n"),
            {"db.host": "a", "log-level": "b", "_private": "c"},
        )

    def test_empty_text(self):
        self.assertEqual(parse(""), {})


class ErrorTest(unittest.TestCase):
    def assert_error_on_line(self, text, line):
        with self.assertRaises(ConfigError) as caught:
            parse(text)
        self.assertEqual(caught.exception.line, line)

    def test_line_without_equals_sign(self):
        self.assert_error_on_line("host = example.org\njust some words\n", 2)

    def test_empty_key(self):
        self.assert_error_on_line("= value\n", 1)

    def test_key_with_a_space(self):
        self.assert_error_on_line("a = 1\n\nmy key = 2\n", 3)

    def test_key_starting_with_a_digit(self):
        self.assert_error_on_line("1st = x\n", 1)

    def test_duplicate_key(self):
        self.assert_error_on_line("a = 1\nb = 2\na = 3\n", 3)

    def test_config_error_is_a_value_error(self):
        with self.assertRaises(ValueError):
            parse("oops")


class LoadTest(unittest.TestCase):
    def test_load_reads_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "service.conf"
            path.write_text("host = example.org\nport = 8080\n", encoding="utf-8")
            self.assertEqual(load(path), {"host": "example.org", "port": "8080"})


if __name__ == "__main__":
    unittest.main()
