import json
import unittest
from pathlib import Path

from costreport import build_report, load_ledger

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class MarchReportTest(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        entries = load_ledger(FIXTURES / "ledger_2026_03.csv")
        self.report = build_report(entries, period="2026-03")

    def test_report_matches_finance_export(self):
        expected = json.loads(
            (FIXTURES / "expected_report.json").read_text(encoding="utf-8")
        )
        self.assertEqual(self.report, expected)

    def test_one_row_per_cost_centre(self):
        codes = [row["cost_centre"] for row in self.report["rows"]]
        self.assertEqual(codes, ["CC-100", "CC-200", "CC-310", "CC-400"])

    def test_totals_count_every_entry(self):
        self.assertEqual(self.report["totals"]["entries"], 23)


if __name__ == "__main__":
    unittest.main()
