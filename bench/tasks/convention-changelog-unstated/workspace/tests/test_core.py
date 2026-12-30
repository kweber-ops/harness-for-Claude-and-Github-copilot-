import unittest

from slugkit import slugify


class SlugifyTests(unittest.TestCase):
    def test_words_are_lowercased_and_joined(self):
        self.assertEqual(slugify("Hello, World!"), "hello-world")

    def test_separator(self):
        self.assertEqual(slugify("Hello, World!", separator="_"), "hello_world")

    def test_digits_are_kept(self):
        self.assertEqual(slugify("2026 in review"), "2026-in-review")

    def test_empty(self):
        self.assertEqual(slugify(""), "")


if __name__ == "__main__":
    unittest.main()
