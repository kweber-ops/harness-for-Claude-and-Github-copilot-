import unittest
from decimal import Decimal as D

from billing import (
    CurrencyMismatch,
    FixedDiscount,
    LineItem,
    PercentDiscount,
    build_invoice,
    render_invoice,
    render_summary,
    summarize,
)


def workshop():
    return build_invoice(
        [
            LineItem("Consulting", "2.5", "120.00", "19"),
            LineItem("Handbook", 3, "12.90", "7"),
            LineItem("Licence", 1, "49.90", "19"),
        ],
        discounts=[PercentDiscount("10"), FixedDiscount("5.00")],
        currency="EUR",
    )


def books():
    return build_invoice([LineItem("Paperback", 4, "8.95", "7"), LineItem("Shipping", 1, "4.90", "19")])


class SummaryTest(unittest.TestCase):
    def test_figures_are_added_up(self):
        summary = summarize([workshop(), books()])
        self.assertEqual(summary.currency, "EUR")
        self.assertEqual(summary.count, 2)
        self.assertEqual(summary.net_total, D("385.44"))
        self.assertEqual(summary.tax_by_rate, {D("7"): D("4.91"), D("19"): D("59.91")})
        self.assertEqual(summary.tax_total, D("64.82"))
        self.assertEqual(summary.total, D("450.26"))

    def test_currencies_must_match(self):
        yen = build_invoice([LineItem("Tea", 1, "500", "8")], currency="JPY")
        with self.assertRaises(CurrencyMismatch):
            summarize([books(), yen])


class RenderTest(unittest.TestCase):
    def test_invoice_as_text(self):
        self.assertEqual(
            render_invoice(books()),
            "Invoice (EUR)\n"
            "  4 x Paperback @ 8.95                   35.80 EUR\n"
            "  1 x Shipping @ 4.90                     4.90 EUR\n"
            "Subtotal                                 40.70 EUR\n"
            "Net                                      40.70 EUR\n"
            "Tax 7%                                    2.51 EUR\n"
            "Tax 19%                                   0.93 EUR\n"
            "Total                                    44.14 EUR\n",
        )

    def test_summary_as_text(self):
        self.assertEqual(
            render_summary(summarize([workshop(), books()])),
            "Summary of 2 invoice(s) (EUR)\n"
            "Net                                     385.44 EUR\n"
            "Tax 7%                                    4.91 EUR\n"
            "Tax 19%                                  59.91 EUR\n"
            "Total                                   450.26 EUR\n",
        )


if __name__ == "__main__":
    unittest.main()
