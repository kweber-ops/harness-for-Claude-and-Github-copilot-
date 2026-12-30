import unittest

from notices import TemplateError, render


class RenderTest(unittest.TestCase):
    def test_plain_field(self):
        self.assertEqual(render("Order {order} has shipped.", {"order": 1042}), "Order 1042 has shipped.")

    def test_text_without_fields_is_unchanged(self):
        self.assertEqual(render("Thank you for your order.", {}), "Thank you for your order.")

    def test_filters_are_applied_from_left_to_right(self):
        self.assertEqual(render("Dear {name|trim|title},", {"name": "  ada lovelace "}), "Dear Ada Lovelace,")

    def test_upper_and_lower(self):
        self.assertEqual(render("{code|upper} / {code|lower}", {"code": "Ab12"}), "AB12 / ab12")

    def test_squeeze(self):
        self.assertEqual(render("{street|squeeze}", {"street": "  12   Mill \t Lane "}), "12 Mill Lane")

    def test_mask(self):
        self.assertEqual(render("{card|mask}", {"card": "4111111111111111"}), "************1111")
        self.assertEqual(render("{card|mask}", {"card": "12345"}), "*2345")
        self.assertEqual(render("{card|mask}", {"card": "123"}), "123")
        self.assertEqual(render("{card|mask}", {"card": ""}), "")

    def test_unknown_field(self):
        with self.assertRaises(TemplateError):
            render("Dear {nmae},", {"name": "Ada"})

    def test_unknown_filter(self):
        with self.assertRaises(TemplateError):
            render("Dear {name|shout},", {"name": "Ada"})


if __name__ == "__main__":
    unittest.main()
