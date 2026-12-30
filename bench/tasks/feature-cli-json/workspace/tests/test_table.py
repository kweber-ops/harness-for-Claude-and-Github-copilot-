import unittest

from wordstats import Counts
from wordstats.table import render_table


class RenderTableTest(unittest.TestCase):
    def test_two_files_get_a_total_row(self):
        table = render_table([("notes.txt", Counts(2, 5, 23)), ("todo.txt", Counts(1, 3, 12))])
        self.assertEqual(
            table,
            "lines  words  chars  file\n"
            "    2      5     23  notes.txt\n"
            "    1      3     12  todo.txt\n"
            "    3      8     35  total\n",
        )

    def test_single_file_has_no_total_row(self):
        table = render_table([("notes.txt", Counts(2, 5, 23))])
        self.assertEqual(
            table,
            "lines  words  chars  file\n"
            "    2      5     23  notes.txt\n",
        )

    def test_long_numbers_widen_their_column(self):
        table = render_table([("big.log", Counts(1234567, 20, 3)), ("small.log", Counts(1, 1, 2))])
        self.assertEqual(
            table,
            "  lines  words  chars  file\n"
            "1234567     20      3  big.log\n"
            "      1      1      2  small.log\n"
            "1234568     21      5  total\n",
        )

    def test_no_rows_is_the_header_alone(self):
        self.assertEqual(render_table([]), "lines  words  chars  file\n")


if __name__ == "__main__":
    unittest.main()
