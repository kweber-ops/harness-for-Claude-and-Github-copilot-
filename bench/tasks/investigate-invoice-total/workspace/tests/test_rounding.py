import unittest
from decimal import Decimal as D

from billing.rounding import round_money, spread


class RoundMoneyTest(unittest.TestCase):
    def test_half_goes_up(self):
        self.assertEqual(round_money(D("0.125"), "EUR"), D("0.13"))
        self.assertEqual(round_money(D("0.135"), "EUR"), D("0.14"))
        self.assertEqual(round_money(D("2.5"), "JPY"), D("3"))

    def test_less_than_half_goes_down(self):
        self.assertEqual(round_money(D("2.4031"), "EUR"), D("2.40"))
        self.assertEqual(round_money(D("25.2"), "JPY"), D("25"))


class SpreadTest(unittest.TestCase):
    def test_largest_loss_gets_the_missing_cent(self):
        shares = spread(D("5.00"), [D("270.00"), D("34.83"), D("44.91")], "EUR")
        self.assertEqual(shares, [D("3.86"), D("0.50"), D("0.64")])

    def test_shares_add_up_to_the_amount(self):
        shares = spread(D("1.00"), [D("1"), D("1"), D("1")], "EUR")
        self.assertEqual(shares, [D("0.34"), D("0.33"), D("0.33")])
        self.assertEqual(sum(shares), D("1.00"))

    def test_equal_losses_are_served_in_order(self):
        self.assertEqual(spread(D("0.01"), [D("10.00"), D("10.00")], "EUR"), [D("0.01"), D("0.00")])

    def test_whole_yen(self):
        self.assertEqual(spread(D("100"), [D("1"), D("2")], "JPY"), [D("33"), D("67")])

    def test_nothing_to_spread(self):
        self.assertEqual(spread(D("0"), [D("1.00"), D("2.00")], "EUR"), [D("0"), D("0")])


if __name__ == "__main__":
    unittest.main()
