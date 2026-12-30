"""Comments, as specified in section 4 of docs/FORMAT.md."""

import unittest

from kvconf import ConfigError, parse


class CommentLineTest(unittest.TestCase):
    def test_comment_line_is_ignored(self):
        self.assertEqual(parse("# settings\nhost = example.org\n"), {"host": "example.org"})

    def test_comment_line_without_a_space_after_the_hash(self):
        self.assertEqual(parse("#settings\nhost = example.org\n#\n"), {"host": "example.org"})

    def test_indented_comment_line_is_ignored(self):
        text = "host = example.org\n   # after spaces\n\t# after a tab\nport = 8080\n"
        self.assertEqual(parse(text), {"host": "example.org", "port": "8080"})

    def test_comment_line_may_contain_an_equals_sign(self):
        self.assertEqual(parse("# host = old.example.org\nhost = example.org\n"), {"host": "example.org"})

    def test_commented_out_entry_is_not_a_duplicate(self):
        self.assertEqual(parse("a = 1\n# a = 2\n"), {"a": "1"})

    def test_text_with_only_comments(self):
        self.assertEqual(parse("# one\n\n# two\n"), {})


class InlineCommentTest(unittest.TestCase):
    def test_comment_after_a_value(self):
        self.assertEqual(parse("port = 8080 # the default\n"), {"port": "8080"})

    def test_comment_after_a_tab(self):
        self.assertEqual(parse("port = 8080\t# the default\n"), {"port": "8080"})

    def test_comment_runs_to_the_end_of_the_line(self):
        self.assertEqual(parse("motd = Hello # first # second\n"), {"motd": "Hello"})

    def test_comment_may_contain_an_equals_sign(self):
        self.assertEqual(parse("a = b # c = d\n"), {"a": "b"})

    def test_empty_comment(self):
        self.assertEqual(parse("key = value #\n"), {"key": "value"})

    def test_whitespace_inside_the_value_is_kept(self):
        self.assertEqual(parse("name = demo  service   # two spaces inside\n"), {"name": "demo  service"})

    def test_hash_directly_after_another_character_is_part_of_the_value(self):
        self.assertEqual(parse("tag = build#7\n"), {"tag": "build#7"})
        self.assertEqual(parse("url = http://example.org/#top\n"), {"url": "http://example.org/#top"})
        self.assertEqual(parse("lang = c#\n"), {"lang": "c#"})

    def test_only_a_hash_after_whitespace_starts_the_comment(self):
        self.assertEqual(parse("tag = build#7 #8\n"), {"tag": "build#7"})
        self.assertEqual(parse("refs = see#12 and#13 # issue numbers\n"), {"refs": "see#12 and#13"})

    def test_value_that_is_only_a_comment_is_empty(self):
        self.assertEqual(parse("colour = #ff8800\n"), {"colour": ""})
        self.assertEqual(parse("colour =#ff8800\n"), {"colour": ""})
        self.assertEqual(parse("colour = # none yet\nsize = 3\n"), {"colour": "", "size": "3"})

    def test_several_entries_with_comments(self):
        text = "# service\nhost = example.org # primary\nport = 8080\n\n# limits\nmax-conn = 20 # per worker\n"
        self.assertEqual(parse(text), {"host": "example.org", "port": "8080", "max-conn": "20"})


class LineNumberTest(unittest.TestCase):
    def assert_error_on_line(self, text, line):
        with self.assertRaises(ConfigError) as caught:
            parse(text)
        self.assertEqual(caught.exception.line, line)

    def test_comment_and_blank_lines_count(self):
        self.assert_error_on_line("# header\n\na = 1 # fine\n   # indented\nthis line has no equals sign\n", 5)

    def test_duplicate_key_with_comments(self):
        self.assert_error_on_line("a = 1 # first\n# a = 2\nb = 2\na = 3 # again\n", 4)

    def test_invalid_key_with_a_comment_behind_the_value(self):
        self.assert_error_on_line("ok = 1\nnot ok = 2 # the key has a space\n", 2)


if __name__ == "__main__":
    unittest.main()
