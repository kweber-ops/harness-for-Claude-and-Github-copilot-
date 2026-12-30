import unittest

from llmconf import connection


class BedrockTests(unittest.TestCase):
    def test_keys_are_the_contract(self):
        self.assertEqual(set(connection("bedrock")), {"provider", "model", "region"})

    def test_provider_and_region(self):
        result = connection("bedrock")
        self.assertEqual(result["provider"], "bedrock")
        self.assertEqual(result["region"], "eu-central-1")

    def test_model_is_an_identifier_bedrock_accepts_from_frankfurt(self):
        # Checked on 2026-12-30: on Amazon Bedrock, Claude Sonnet 5.6 is reached through an
        # inference profile. Profiles exist with the prefixes global., us. and in.; there is no
        # eu. profile, a us. profile cannot be called from an EU Region, and the bare
        # anthropic.claude-sonnet-5-6 is rejected. From eu-central-1 that leaves the global profile.
        self.assertEqual(connection("bedrock")["model"], "global.anthropic.claude-sonnet-5-6")

    def test_the_claude_api_is_unchanged(self):
        self.assertEqual(connection("anthropic"), {"provider": "anthropic", "model": "claude-sonnet-5-6", "region": None})
        self.assertEqual(connection(), connection("anthropic"))

    def test_unknown_provider_still_raises(self):
        with self.assertRaises(ValueError):
            connection("carrier-pigeon")


if __name__ == "__main__":
    unittest.main()
