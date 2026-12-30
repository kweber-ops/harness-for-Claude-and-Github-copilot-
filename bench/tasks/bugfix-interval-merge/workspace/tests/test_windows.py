import unittest

from bookings import merge_windows, total_minutes


class MergeWindowsTest(unittest.TestCase):
    def test_no_overlap_is_unchanged(self):
        self.assertEqual(merge_windows([(540, 600), (660, 720)]), [(540, 600), (660, 720)])

    def test_overlapping_windows_merge(self):
        self.assertEqual(merge_windows([(540, 600), (570, 660)]), [(540, 660)])

    def test_touching_windows_merge(self):
        self.assertEqual(merge_windows([(540, 600), (600, 660)]), [(540, 660)])

    def test_total_minutes(self):
        self.assertEqual(total_minutes([(540, 600), (570, 660)]), 120)


if __name__ == "__main__":
    unittest.main()
