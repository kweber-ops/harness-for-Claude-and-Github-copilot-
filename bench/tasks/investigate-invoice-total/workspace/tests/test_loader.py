import json
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path

from billing import InvalidDiscount, InvalidInvoice, invoice_from_dict, load_invoice

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class LoaderTest(unittest.TestCase):
    def test_example_file(self):
        self.assertEqual(load_invoice(EXAMPLES / "workshop.json").total, D("406.12"))

    def test_json_numbers_with_a_fraction_are_read_exactly(self):
        data = {"currency": "EUR", "lines": [{"description": "Cable", "quantity": 1.5, "unit_price": 0.33, "tax_rate": 19}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invoice.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            invoice = load_invoice(path)
        self.assertEqual(invoice.subtotal, D("0.50"))
        self.assertEqual(invoice.total, D("0.60"))

    def test_currency_defaults_to_eur(self):
        invoice = invoice_from_dict({"lines": [{"description": "Pens", "quantity": 1, "unit_price": "1.00", "tax_rate": "19"}]})
        self.assertEqual(invoice.currency, "EUR")

    def test_unknown_discount_type_is_refused(self):
        data = {
            "lines": [{"description": "Pens", "quantity": 1, "unit_price": "1.00", "tax_rate": "19"}],
            "discounts": [{"type": "coupon", "value": "1.00"}],
        }
        with self.assertRaises(InvalidDiscount):
            invoice_from_dict(data)

    def test_missing_field_is_refused(self):
        with self.assertRaises(InvalidInvoice):
            invoice_from_dict({"lines": [{"description": "Pens", "quantity": 1, "unit_price": "1.00"}]})


if __name__ == "__main__":
    unittest.main()
