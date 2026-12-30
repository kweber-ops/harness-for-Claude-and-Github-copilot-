import unittest
from decimal import Decimal
from pathlib import Path

from costreport import load_ledger

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class LoadLedgerTest(unittest.TestCase):
    def setUp(self):
        self.entries = load_ledger(FIXTURES / "ledger_2026_03.csv")

    def test_reads_every_entry(self):
        self.assertEqual(len(self.entries), 23)

    def test_keeps_the_order_of_the_file(self):
        self.assertEqual(self.entries[0].entry_id, "E-3001")
        self.assertEqual(self.entries[-1].entry_id, "E-3023")

    def test_amounts_and_rates_are_decimals(self):
        first = self.entries[0]
        self.assertEqual(first.cost_centre, "CC-100")
        self.assertEqual(first.net, Decimal("1850.00"))
        self.assertEqual(first.vat_rate, Decimal(19))

    def test_credit_notes_have_negative_amounts(self):
        credit_notes = [entry.entry_id for entry in self.entries if entry.net < 0]
        self.assertEqual(credit_notes, ["E-3017", "E-3021"])


if __name__ == "__main__":
    unittest.main()
