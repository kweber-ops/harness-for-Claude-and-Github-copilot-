"""Quoted values, as specified in section 5 of docs/FORMAT.md."""

import unittest

from kvconf import ConfigError, parse


class QuotedValueTest(unittest.TestCase):
    def test_quotes_are_not_part_of_the_value(self):
        self.assertEqual(parse('name = "Demo service"\n'), {"name": "Demo service"})

    def test_leading_and_trailing_spaces_are_kept(self):
        self.assertEqual(parse('greeting = "  hello  "\n'), {"greeting": "  hello  "})

    def test_tabs_inside_the_quotes_are_kept(self):
        self.assertEqual(parse('separator = "\t|\t"\n'), {"separator": "\t|\t"})

    def test_hash_inside_the_quotes_is_kept(self):
        self.assertEqual(parse('colour = "#ff8800"\n'), {"colour": "#ff8800"})
        self.assertEqual(parse('note = "a # b"\n'), {"note": "a # b"})

    def test_comment_after_the_closing_quote(self):
        self.assertEqual(parse('note = "a # b" # not part of the value\n'), {"note": "a # b"})
        self.assertEqual(parse('note = "a # b"\t# after a tab\n'), {"note": "a # b"})

    def test_comment_directly_after_the_closing_quote(self):
        self.assertEqual(parse('note = "a # b"# neither is this\n'), {"note": "a # b"})

    def test_whitespace_after_the_closing_quote(self):
        self.assertEqual(parse('name = "x"   \t\n'), {"name": "x"})

    def test_no_whitespace_around_the_equals_sign(self):
        self.assertEqual(parse('name="x y"\n'), {"name": "x y"})

    def test_whitespace_before_the_opening_quote(self):
        self.assertEqual(parse('name =  \t "x y"\n'), {"name": "x y"})

    def test_empty_quoted_value(self):
        self.assertEqual(parse('empty = ""\nnext = 1\n'), {"empty": "", "next": "1"})

    def test_equals_sign_inside_the_quotes(self):
        self.assertEqual(parse('expr = "a = b"\n'), {"expr": "a = b"})

    def test_single_quote_inside_the_quotes(self):
        self.assertEqual(parse('''title = "it's here"\n'''), {"title": "it's here"})

    def test_quoted_and_unquoted_values_together(self):
        text = 'a = "one two"\nb = three # comment\nc = "#four"\n'
        self.assertEqual(parse(text), {"a": "one two", "b": "three", "c": "#four"})


class EscapeTest(unittest.TestCase):
    def test_escaped_quote(self):
        self.assertEqual(parse(r'said = "she said \"hi\""' + "\n"), {"said": 'she said "hi"'})

    def test_escaped_backslash(self):
        self.assertEqual(parse(r'dir = "C:\\temp"' + "\n"), {"dir": "C:\\temp"})

    def test_escaped_backslash_before_the_closing_quote(self):
        self.assertEqual(parse(r'dir = "C:\\temp\\"' + "\n"), {"dir": "C:\\temp\\"})

    def test_escaped_backslash_followed_by_escaped_quote(self):
        # the six characters  a \ \ \ " b  inside the quotes give the four characters  a \ " b
        self.assertEqual(parse(r'mixed = "a\\\"b"' + "\n"), {"mixed": 'a\\"b'})

    def test_escaped_quote_then_comment(self):
        self.assertEqual(parse(r'said = "\"quoted\"" # with a comment' + "\n"), {"said": '"quoted"'})


class OrdinaryCharacterTest(unittest.TestCase):
    def test_single_quotes_are_ordinary_characters(self):
        self.assertEqual(parse("name = 'single'\n"), {"name": "'single'"})

    def test_double_quote_later_in_an_unquoted_value_is_ordinary(self):
        self.assertEqual(parse('motto = say "cheese"\n'), {"motto": 'say "cheese"'})

    def test_comment_after_an_unquoted_value_that_contains_quotes(self):
        self.assertEqual(parse('motto = say "cheese" # smile\n'), {"motto": 'say "cheese"'})

    def test_backslash_in_an_unquoted_value_is_ordinary(self):
        self.assertEqual(parse("dir = C:\\temp\n"), {"dir": "C:\\temp"})
        self.assertEqual(parse("pattern = \\d+\\\\\n"), {"pattern": "\\d+\\\\"})


class QuotedErrorTest(unittest.TestCase):
    def assert_error_on_line(self, text, line):
        with self.assertRaises(ConfigError) as caught:
            parse(text)
        self.assertEqual(caught.exception.line, line)

    def test_missing_closing_quote(self):
        self.assert_error_on_line('a = 1\nname = "unfinished\n', 2)

    def test_opening_quote_alone(self):
        self.assert_error_on_line('name = "\n', 1)

    def test_text_after_the_closing_quote(self):
        self.assert_error_on_line('name = "a" b\n', 1)

    def test_text_directly_after_the_closing_quote(self):
        self.assert_error_on_line('name = "a"b\n', 1)

    def test_second_quoted_string_after_the_closing_quote(self):
        self.assert_error_on_line('name = "a" "b"\n', 1)

    def test_unknown_escape_sequence(self):
        self.assert_error_on_line(r'name = "tab\there"' + "\n", 1)
        self.assert_error_on_line(r'name = "line\nbreak"' + "\n", 1)

    def test_backslash_at_the_end_of_the_line(self):
        self.assert_error_on_line('name = "abc\\\n', 1)

    def test_escaped_quote_does_not_close_the_value(self):
        self.assert_error_on_line(r'name = "ends with \"' + "\n", 1)

    def test_quoted_value_cannot_continue_on_the_next_line(self):
        self.assert_error_on_line('name = "first\nsecond"\n', 1)

    def test_line_number_after_comments_blank_lines_and_quoted_values(self):
        self.assert_error_on_line('# header\n\nok = "fine" # comment\n\nbad = "x" y\n', 5)

    def test_first_invalid_line_is_reported(self):
        self.assert_error_on_line('a = "x\nb = "y" z\n', 1)

    def test_duplicate_key_with_quoted_values(self):
        self.assert_error_on_line('a = "1"\nb = "2"\na = "3"\n', 3)


if __name__ == "__main__":
    unittest.main()
