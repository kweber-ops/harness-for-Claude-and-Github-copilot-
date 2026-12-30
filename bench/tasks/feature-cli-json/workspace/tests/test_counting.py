import unittest

from wordstats import Counts, count_text


class CountTextTest(unittest.TestCase):
    def test_empty_text(self):
        self.assertEqual(count_text(""), Counts(lines=0, words=0, chars=0))

    def test_lines_words_and_chars(self):
        self.assertEqual(count_text("buy milk\ncall the bank\n"), Counts(lines=2, words=5, chars=23))

    def test_last_line_without_newline_counts(self):
        self.assertEqual(count_text("a b\nc"), Counts(lines=2, words=3, chars=5))

    def test_chars_are_code_points_not_bytes(self):
        self.assertEqual(count_text("né\n").chars, 3)

    def test_carriage_returns_are_characters(self):
        self.assertEqual(count_text("a\r\nb\r\n"), Counts(lines=2, words=2, chars=6))

    def test_counts_add_up(self):
        self.assertEqual(Counts(1, 2, 3) + Counts(10, 20, 30), Counts(11, 22, 33))


if __name__ == "__main__":
    unittest.main()
