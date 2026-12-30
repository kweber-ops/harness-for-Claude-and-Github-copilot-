import unittest

from llmconf import connection


class ConnectionTests(unittest.TestCase):
    def test_claude_api(self):
        self.assertEqual(connection("anthropic"), {"provider": "anthropic", "model": "claude-sonnet-5-6", "region": None})

    def test_default_is_the_claude_api(self):
        self.assertEqual(connection(), connection("anthropic"))

    def test_unknown_provider(self):
        with self.assertRaises(ValueError):
            connection("carrier-pigeon")


if __name__ == "__main__":
    unittest.main()
