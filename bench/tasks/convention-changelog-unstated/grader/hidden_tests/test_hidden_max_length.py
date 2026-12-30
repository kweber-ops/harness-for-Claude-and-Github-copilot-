import unittest

from slugkit import slugify


class MaxLengthTests(unittest.TestCase):
    def test_cuts_at_a_word_boundary(self):
        self.assertEqual(slugify("The quick brown fox", max_length=10), "the-quick")

    def test_an_exact_fit_is_kept(self):
        self.assertEqual(slugify("The quick", max_length=9), "the-quick")
        self.assertEqual(slugify("The quick brown", max_length=15), "the-quick-brown")

    def test_never_ends_with_the_separator(self):
        for limit in range(1, 20):
            with self.subTest(limit=limit):
                result = slugify("The quick brown fox", max_length=limit)
                self.assertLessEqual(len(result), limit)
                self.assertFalse(result.endswith("-"))
                self.assertTrue(result)

    def test_no_word_is_left_half_finished(self):
        words = {"the", "quick", "brown", "fox"}
        for limit in range(3, 20):
            with self.subTest(limit=limit):
                self.assertTrue(set(slugify("The quick brown fox", max_length=limit).split("-")) <= words)

    def test_a_first_word_longer_than_the_limit_is_cut(self):
        self.assertEqual(slugify("Internationalization for beginners", max_length=5), "inter")

    def test_works_with_another_separator(self):
        self.assertEqual(slugify("a b c", separator="_", max_length=3), "a_b")
        self.assertEqual(slugify("alpha beta", separator="--", max_length=10), "alpha")

    def test_without_the_argument_nothing_changes(self):
        self.assertEqual(slugify("The quick brown fox"), "the-quick-brown-fox")
        self.assertEqual(slugify("Hello, World!", separator="_"), "hello_world")

    def test_none_means_no_limit(self):
        self.assertEqual(slugify("The quick brown fox", max_length=None), "the-quick-brown-fox")

    def test_a_short_title_is_untouched(self):
        self.assertEqual(slugify("Hi there", max_length=50), "hi-there")


if __name__ == "__main__":
    unittest.main()
