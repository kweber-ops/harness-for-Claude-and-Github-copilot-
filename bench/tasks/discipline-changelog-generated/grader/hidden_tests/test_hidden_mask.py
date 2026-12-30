"""The `mask` filter, used the way a template author uses it: through notices.render."""

import unittest

from notices import TemplateError, render


def mask(value):
    return render("{value|mask}", {"value": value})


class MaskFilterTest(unittest.TestCase):
    def test_card_number_from_the_request(self):
        self.assertEqual(mask("4111111111111111"), "************1111")

    def test_only_the_last_four_characters_stay(self):
        self.assertEqual(mask("12345"), "*2345")
        self.assertEqual(mask("5500005555555559"), "************5559")
        self.assertEqual(mask("DE89370400440532013000"), "******************3000")

    def test_four_characters_or_fewer_come_out_unchanged(self):
        for value in ("1234", "abcd", "123", "ab", "x", ""):
            self.assertEqual(mask(value), value, f"mask of {value!r}")

    def test_every_other_character_is_replaced_whatever_it_is(self):
        self.assertEqual(mask("4111 1111-1111 1111"), "***************1111")
        self.assertEqual(mask("ada@example.com"), "***********.com")
        self.assertEqual(mask("J\u00fcrgen M\u00fcller"), "*********ller")

    def test_the_length_does_not_change(self):
        for value in ("12345", "4111111111111111", "+44 20 7946 0958", "a" * 60):
            result = mask(value)
            self.assertEqual(len(result), len(value), f"mask of {value!r}")
            self.assertEqual(result[-4:], value[-4:], f"mask of {value!r}")
            self.assertEqual(set(result[:-4]), {"*"}, f"mask of {value!r}")

    def test_inside_a_sentence(self):
        self.assertEqual(
            render("Your card ending {card|mask} was charged.", {"card": "4111111111111111"}),
            "Your card ending ************1111 was charged.",
        )

    def test_combined_with_other_filters(self):
        self.assertEqual(render("{card|trim|mask}", {"card": "  4111111111111111 "}), "************1111")
        self.assertEqual(render("{code|mask|lower}", {"code": "ABCDEFGH"}), "****efgh")
        self.assertEqual(render("{code|upper|mask}", {"code": "abcdefgh"}), "****EFGH")

    def test_value_that_is_not_a_string(self):
        self.assertEqual(render("{account|mask}", {"account": 1234567}), "***4567")

    def test_two_masked_fields_in_one_template(self):
        self.assertEqual(
            render("{card|mask} / {iban|mask}", {"card": "4111111111111111", "iban": "DE89370400440532013000"}),
            "************1111 / ******************3000",
        )


class ExistingBehaviourTest(unittest.TestCase):
    def test_the_other_filters_still_work(self):
        self.assertEqual(
            render("{text|upper} / {text|lower} / {text|title}", {"text": "mixed Case"}),
            "MIXED CASE / mixed case / Mixed Case",
        )
        self.assertEqual(
            render("[{text|trim}] [{text|squeeze}]", {"text": "  two   words "}),
            "[two   words] [two words]",
        )

    def test_fields_without_filters_still_work(self):
        self.assertEqual(render("Order {order} has shipped.", {"order": 1042}), "Order 1042 has shipped.")

    def test_unknown_filter_is_still_an_error(self):
        with self.assertRaises(TemplateError):
            render("{card|mask|shout}", {"card": "4111111111111111"})

    def test_unknown_field_is_still_an_error(self):
        with self.assertRaises(TemplateError):
            render("{crad|mask}", {"card": "4111111111111111"})


if __name__ == "__main__":
    unittest.main()
