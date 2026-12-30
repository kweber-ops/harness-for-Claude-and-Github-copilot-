import unittest
from decimal import Decimal as D

from billing import FixedDiscount, InvalidDiscount, PercentDiscount
from billing.discounts import apply_discounts

AMOUNTS = [D("300.00"), D("38.70"), D("49.90")]


class ApplyDiscountsTest(unittest.TestCase):
    def test_no_discount_changes_nothing(self):
        self.assertEqual(apply_discounts(AMOUNTS, [], "EUR"), AMOUNTS)

    def test_percentage_is_taken_off_every_line(self):
        left = apply_discounts(AMOUNTS, [PercentDiscount("10")], "EUR")
        self.assertEqual(left, [D("270.00"), D("34.83"), D("44.91")])

    def test_percentages_are_added_up(self):
        left = apply_discounts([D("200.00")], [PercentDiscount("10"), PercentDiscount("5")], "EUR")
        self.assertEqual(left, [D("170.00")])

    def test_fixed_discount_is_spread_in_proportion(self):
        left = apply_discounts([D("60.00"), D("40.00")], [FixedDiscount("10.00")], "EUR")
        self.assertEqual(left, [D("54.00"), D("36.00")])

    def test_percentage_comes_before_fixed_whatever_the_order(self):
        expected = [D("266.14"), D("34.33"), D("44.27")]
        self.assertEqual(apply_discounts(AMOUNTS, [PercentDiscount("10"), FixedDiscount("5.00")], "EUR"), expected)
        self.assertEqual(apply_discounts(AMOUNTS, [FixedDiscount("5.00"), PercentDiscount("10")], "EUR"), expected)

    def test_more_than_100_percent_is_refused(self):
        with self.assertRaises(InvalidDiscount):
            apply_discounts(AMOUNTS, [PercentDiscount("60"), PercentDiscount("50")], "EUR")

    def test_fixed_discount_larger_than_the_rest_is_refused(self):
        with self.assertRaises(InvalidDiscount):
            apply_discounts([D("10.00")], [PercentDiscount("50"), FixedDiscount("5.01")], "EUR")

    def test_fixed_discount_with_too_many_decimals_is_refused(self):
        with self.assertRaises(InvalidDiscount):
            apply_discounts([D("1000")], [FixedDiscount("10.5")], "JPY")


class DiscountValuesTest(unittest.TestCase):
    def test_percentage_must_be_between_0_and_100(self):
        for bad in ("0", "-5", "100.01"):
            with self.assertRaises(InvalidDiscount):
                PercentDiscount(bad)

    def test_fixed_amount_must_be_positive(self):
        with self.assertRaises(InvalidDiscount):
            FixedDiscount("0")


if __name__ == "__main__":
    unittest.main()
