import unittest
from decimal import Decimal as D

from billing import TaxLine
from billing.tax import tax_breakdown


class TaxBreakdownTest(unittest.TestCase):
    def test_single_line(self):
        self.assertEqual(tax_breakdown([(D("19"), D("100.00"))], "EUR"), (TaxLine(D("19"), D("100.00"), D("19.00")),))

    def test_rates_come_out_lowest_first(self):
        lines = [(D("19"), D("100.00")), (D("0"), D("15.00")), (D("7"), D("20.00"))]
        self.assertEqual([line.rate for line in tax_breakdown(lines, "EUR")], [D("0"), D("7"), D("19")])

    def test_lines_with_the_same_rate_form_one_group(self):
        lines = [(D("19"), D("100.00")), (D("7"), D("20.00")), (D("19"), D("50.00"))]
        self.assertEqual(
            tax_breakdown(lines, "EUR"),
            (TaxLine(D("7"), D("20.00"), D("1.40")), TaxLine(D("19"), D("150.00"), D("28.50"))),
        )

    def test_19_and_19_point_0_are_the_same_rate(self):
        lines = [(D("19"), D("10.00")), (D("19.0"), D("20.00"))]
        self.assertEqual(tax_breakdown(lines, "EUR"), (TaxLine(D("19"), D("30.00"), D("5.70")),))

    def test_tax_is_rounded_once_per_rate_not_line_by_line(self):
        # 19 % of 2.97 is 0.5643; line by line it would be three times 0.19
        lines = [(D("19"), D("0.99"))] * 3
        self.assertEqual(tax_breakdown(lines, "EUR"), (TaxLine(D("19"), D("2.97"), D("0.56")),))

    def test_lines_that_round_down_alone_can_round_up_together(self):
        # 19 % of 0.26 is 0.0494; line by line it would be twice 0.02
        lines = [(D("19"), D("0.13")), (D("19"), D("0.13"))]
        self.assertEqual(tax_breakdown(lines, "EUR")[0].tax, D("0.05"))

    def test_groups_are_rounded_separately(self):
        # 7 %: 0.1456 -> 0.15 and 19 %: 0.5662 -> 0.57; rounding their sum once would give 0.71
        lines = [(D("19"), D("1.49")), (D("7"), D("1.04")), (D("19"), D("1.49")), (D("7"), D("1.04"))]
        self.assertEqual([line.tax for line in tax_breakdown(lines, "EUR")], [D("0.15"), D("0.57")])

    def test_tax_is_rounded_half_up(self):
        self.assertEqual(tax_breakdown([(D("7"), D("22.50"))], "EUR")[0].tax, D("1.58"))

    def test_zero_rate_has_no_tax(self):
        self.assertEqual(tax_breakdown([(D("0"), D("15.00"))], "EUR")[0].tax, D("0"))

    def test_whole_yen(self):
        self.assertEqual(tax_breakdown([(D("8"), D("315"))], "JPY")[0].tax, D("25"))


if __name__ == "__main__":
    unittest.main()
