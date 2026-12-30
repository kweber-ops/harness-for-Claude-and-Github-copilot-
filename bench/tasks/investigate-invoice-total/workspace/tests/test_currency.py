import unittest
from decimal import Decimal

from billing import UnknownCurrency, format_money
from billing.currency import decimal_places, minor_unit


class CurrencyTest(unittest.TestCase):
    def test_decimal_places(self):
        self.assertEqual(decimal_places("EUR"), 2)
        self.assertEqual(decimal_places("JPY"), 0)

    def test_minor_unit(self):
        self.assertEqual(minor_unit("USD"), Decimal("0.01"))
        self.assertEqual(minor_unit("JPY"), Decimal("1"))

    def test_unknown_currency_is_refused(self):
        with self.assertRaises(UnknownCurrency):
            decimal_places("XXX")

    def test_format_money(self):
        self.assertEqual(format_money(Decimal("1234.5"), "EUR"), "1,234.50 EUR")
        self.assertEqual(format_money(Decimal("1234567"), "JPY"), "1,234,567 JPY")
        self.assertEqual(format_money(Decimal("-43.86"), "EUR"), "-43.86 EUR")


if __name__ == "__main__":
    unittest.main()
