import unittest

from bookings import merge_windows, total_minutes


def assert_disjoint_sorted(case, windows):
    for (s1, e1), (s2, e2) in zip(windows, windows[1:]):
        case.assertLess(e1, s2, f"{(s1, e1)} and {(s2, e2)} overlap or touch")
    for start, end in windows:
        case.assertLess(start, end)


class HiddenMergeWindowsTest(unittest.TestCase):
    def test_unordered_input(self):
        self.assertEqual(merge_windows([(660, 720), (540, 600), (570, 630)]), [(540, 630), (660, 720)])

    def test_unordered_input_all_overlapping(self):
        self.assertEqual(merge_windows([(600, 700), (500, 650), (640, 800)]), [(500, 800)])

    def test_contained_window_does_not_shrink(self):
        self.assertEqual(merge_windows([(540, 720), (600, 660)]), [(540, 720)])

    def test_contained_window_unordered(self):
        self.assertEqual(merge_windows([(600, 660), (540, 720), (700, 710)]), [(540, 720)])

    def test_touching_unordered(self):
        self.assertEqual(merge_windows([(600, 660), (540, 600)]), [(540, 660)])

    def test_empty(self):
        self.assertEqual(merge_windows([]), [])

    def test_single(self):
        self.assertEqual(merge_windows([(1, 2)]), [(1, 2)])

    def test_duplicates(self):
        self.assertEqual(merge_windows([(10, 20), (10, 20), (10, 20)]), [(10, 20)])

    def test_input_not_modified(self):
        windows = [(660, 720), (540, 600)]
        merge_windows(windows)
        self.assertEqual(windows, [(660, 720), (540, 600)])

    def test_result_is_disjoint_and_sorted(self):
        windows = [(30, 40), (0, 5), (35, 50), (5, 6), (100, 101), (49, 60), (2, 3)]
        result = merge_windows(windows)
        assert_disjoint_sorted(self, result)
        self.assertEqual(result, [(0, 6), (30, 60), (100, 101)])

    def test_total_minutes_unordered_with_containment(self):
        self.assertEqual(total_minutes([(600, 660), (540, 720)]), 180)

    def test_still_correct_for_ordered_input(self):
        self.assertEqual(merge_windows([(540, 600), (570, 660), (700, 710)]), [(540, 660), (700, 710)])


if __name__ == "__main__":
    unittest.main()
