import unittest
from decimal import Decimal as D

from billing import (
    FixedDiscount,
    InvalidInvoice,
    LineItem,
    PercentDiscount,
    TaxLine,
    UnknownCurrency,
    build_invoice,
    quote_total,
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


class BuildInvoiceTest(unittest.TestCase):
    def test_worked_example_from_the_rules(self):
        invoice = workshop()
        self.assertEqual(invoice.subtotal, D("388.60"))
        self.assertEqual(invoice.discount_total, D("43.86"))
        self.assertEqual(invoice.net_total, D("344.74"))
        self.assertEqual(
            invoice.tax_lines,
            (TaxLine(D("7"), D("34.33"), D("2.40")), TaxLine(D("19"), D("310.41"), D("58.98"))),
        )
        self.assertEqual(invoice.tax_total, D("61.38"))
        self.assertEqual(invoice.total, D("406.12"))

    def test_invoice_without_discounts(self):
        invoice = build_invoice([LineItem("Paperback", 4, "8.95", "7"), LineItem("Shipping", 1, "4.90", "19")])
        self.assertEqual(invoice.currency, "EUR")
        self.assertEqual(invoice.discount_total, D("0"))
        self.assertEqual(invoice.net_total, D("40.70"))
        self.assertEqual(invoice.tax_total, D("3.44"))
        self.assertEqual(invoice.total, D("44.14"))

    def test_invoice_in_yen(self):
        invoice = build_invoice(
            [LineItem("Tea", "2.5", "101", "8"), LineItem("Teapot", 1, "4800", "10")],
            discounts=[FixedDiscount("300")],
            currency="JPY",
        )
        self.assertEqual(invoice.subtotal, D("5053"))
        self.assertEqual(invoice.net_total, D("4753"))
        self.assertEqual(invoice.tax_lines, (TaxLine(D("8"), D("238"), D("19")), TaxLine(D("10"), D("4515"), D("452"))))
        self.assertEqual(invoice.total, D("5224"))

    def test_total_is_net_plus_tax(self):
        invoice = workshop()
        self.assertEqual(invoice.total, invoice.net_total + invoice.tax_total)
        self.assertEqual(invoice.tax_total, sum(line.tax for line in invoice.tax_lines))
        self.assertEqual(invoice.net_total, invoice.subtotal - invoice.discount_total)

    def test_an_invoice_needs_a_line(self):
        with self.assertRaises(InvalidInvoice):
            build_invoice([])

    def test_unknown_currency_is_refused(self):
        with self.assertRaises(UnknownCurrency):
            build_invoice([LineItem("Pens", 1, "1.00", "19")], currency="CHF")


class QuoteTotalTest(unittest.TestCase):
    def test_quote_is_the_total_of_the_invoice(self):
        invoice = workshop()
        self.assertEqual(quote_total(invoice.items, invoice.discounts, invoice.currency), D("406.12"))

    def test_quote_without_discounts(self):
        items = [LineItem("Paperback", 4, "8.95", "7"), LineItem("Shipping", 1, "4.90", "19")]
        self.assertEqual(quote_total(items), D("44.14"))

    def test_quote_needs_a_line(self):
        with self.assertRaises(InvalidInvoice):
            quote_total([])


if __name__ == "__main__":
    unittest.main()
