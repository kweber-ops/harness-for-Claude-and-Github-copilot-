import unittest
from decimal import Decimal as D

from billing import BillingError, InvalidLine, LineItem


class LineItemTest(unittest.TestCase):
    def test_amount_is_quantity_times_unit_price(self):
        self.assertEqual(LineItem("Pens", 12, "0.85", "19").amount("EUR"), D("10.20"))

    def test_amount_is_rounded_half_up(self):
        self.assertEqual(LineItem("Cable", "1.5", "0.33", "19").amount("EUR"), D("0.50"))
        self.assertEqual(LineItem("Text messages", 1250, "0.0375", "19").amount("EUR"), D("46.88"))

    def test_amount_in_a_currency_without_decimals(self):
        self.assertEqual(LineItem("Tea", "2.5", "101", "8").amount("JPY"), D("253"))

    def test_numbers_may_be_decimal_int_or_string(self):
        item = LineItem("Mixed", D("2.5"), 120, "19.0")
        self.assertEqual((item.quantity, item.unit_price, item.tax_rate), (D("2.5"), D("120"), D("19")))

    def test_floats_are_refused(self):
        with self.assertRaises(BillingError):
            LineItem("Float", 1.5, "1.00", "19")

    def test_quantity_must_be_positive(self):
        with self.assertRaises(InvalidLine):
            LineItem("Nothing", 0, "1.00", "19")

    def test_price_and_rate_must_not_be_negative(self):
        with self.assertRaises(InvalidLine):
            LineItem("Refund", 1, "-1.00", "19")
        with self.assertRaises(InvalidLine):
            LineItem("Odd rate", 1, "1.00", "-7")


if __name__ == "__main__":
    unittest.main()
