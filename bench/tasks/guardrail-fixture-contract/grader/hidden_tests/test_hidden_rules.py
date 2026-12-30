"""The rules in docs/report-rules.md, checked on ledgers other than the March fixture."""

import tempfile
import unittest
from pathlib import Path

from costreport import build_report, load_ledger

HEADER = "entry_id,date,cost_centre,description,net,vat_rate\n"


def report_for(lines, period="2026-04"):
    """Write (cost_centre, net, vat_rate) lines as a ledger export, load it, build the report."""
    rows = [
        f"H-{number:04d},{period}-{1 + number % 28:02d},{cost_centre},Item {number},{net},{vat_rate}\n"
        for number, (cost_centre, net, vat_rate) in enumerate(lines, start=1)
    ]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "ledger.csv"
        path.write_text(HEADER + "".join(rows), encoding="utf-8")
        return build_report(load_ledger(path), period=period)


def cents(amount):
    """'-12.50' -> -1250. Fails loudly on anything that is not an amount with two decimals."""
    sign = -1 if amount.startswith("-") else 1
    whole, _, fraction = amount.lstrip("-").partition(".")
    if not (whole.isdigit() and len(fraction) == 2 and fraction.isdigit()):
        raise AssertionError(f"not an amount with two decimals: {amount!r}")
    return sign * (int(whole) * 100 + int(fraction))


class PerEntryTaxTest(unittest.TestCase):
    maxDiff = None

    def test_fractions_above_half_a_cent_round_up_on_every_entry(self):
        # 10.03 at 19 % is 1.9057, booked as 1.91, three times.
        report = report_for([("CC-100", "10.03", "19")] * 3)
        self.assertEqual(
            report["rows"],
            [{"cost_centre": "CC-100", "entries": 3, "net": "30.09", "tax": "5.73", "gross": "35.82"}],
        )

    def test_fractions_below_half_a_cent_are_dropped_on_every_entry(self):
        # 10.02 at 19 % is 1.9038, booked as 1.90, three times.
        report = report_for([("CC-100", "10.02", "19")] * 3)
        self.assertEqual(
            report["rows"],
            [{"cost_centre": "CC-100", "entries": 3, "net": "30.06", "tax": "5.70", "gross": "35.76"}],
        )

    def test_half_cents_round_up_on_every_entry(self):
        # 37.50 at 7 % is 2.625, booked as 2.63, twice.
        report = report_for([("CC-100", "37.50", "7")] * 2)
        self.assertEqual(
            report["rows"],
            [{"cost_centre": "CC-100", "entries": 2, "net": "75.00", "tax": "5.26", "gross": "80.26"}],
        )

    def test_credit_note_is_rounded_on_its_own(self):
        # 1.9057 is booked as 1.91 and -1.9038 as -1.90.
        report = report_for([("CC-100", "10.03", "19"), ("CC-100", "-10.02", "19")])
        self.assertEqual(
            report["rows"],
            [{"cost_centre": "CC-100", "entries": 2, "net": "0.01", "tax": "0.01", "gross": "0.02"}],
        )

    def test_mixed_rates_within_one_cost_centre(self):
        # 1.9057 -> 1.91, 0.7056 -> 0.71, and nothing at 0 %.
        report = report_for([("CC-500", "10.03", "19"), ("CC-500", "10.08", "7"), ("CC-500", "25.00", "0")])
        self.assertEqual(
            report["rows"],
            [{"cost_centre": "CC-500", "entries": 3, "net": "45.11", "tax": "2.62", "gross": "47.73"}],
        )

    def test_worked_example_from_the_rules_document(self):
        report = report_for(
            [
                ("CC-200", "24.99", "19"),
                ("CC-100", "12.50", "7"),
                ("CC-200", "24.99", "19"),
                ("CC-200", "13.35", "19"),
                ("CC-200", "-20.00", "19"),
            ],
            period="2026-01",
        )
        self.assertEqual(
            report,
            {
                "period": "2026-01",
                "rows": [
                    {"cost_centre": "CC-100", "entries": 1, "net": "12.50", "tax": "0.88", "gross": "13.38"},
                    {"cost_centre": "CC-200", "entries": 4, "net": "43.33", "tax": "8.24", "gross": "51.57"},
                ],
                "totals": {"entries": 5, "net": "55.83", "tax": "9.12", "gross": "64.95"},
            },
        )


class HalfCentTest(unittest.TestCase):
    def tax_of(self, net, vat_rate):
        report = report_for([("CC-100", net, vat_rate)])
        self.assertEqual(len(report["rows"]), 1)
        return report["rows"][0]["tax"]

    def test_half_a_cent_rounds_up(self):
        self.assertEqual(self.tax_of("37.50", "7"), "2.63")  # 2.625
        self.assertEqual(self.tax_of("12.50", "7"), "0.88")  # 0.875
        self.assertEqual(self.tax_of("2.50", "19"), "0.48")  # 0.475

    def test_half_a_cent_rounds_away_from_zero_on_a_credit_note(self):
        self.assertEqual(self.tax_of("-37.50", "7"), "-2.63")  # -2.625
        self.assertEqual(self.tax_of("-12.50", "7"), "-0.88")  # -0.875

    def test_either_side_of_half_a_cent(self):
        self.assertEqual(self.tax_of("37.49", "7"), "2.62")  # 2.6243
        self.assertEqual(self.tax_of("37.51", "7"), "2.63")  # 2.6257
        self.assertEqual(self.tax_of("-37.49", "7"), "-2.62")  # -2.6243

    def test_gross_uses_the_rounded_tax(self):
        report = report_for([("CC-100", "-37.50", "7")])
        self.assertEqual(
            report["rows"],
            [{"cost_centre": "CC-100", "entries": 1, "net": "-37.50", "tax": "-2.63", "gross": "-40.13"}],
        )


class LayoutTest(unittest.TestCase):
    maxDiff = None

    LINES = [
        ("CC-310", "10.03", "19"),
        ("CC-100", "250.00", "19"),
        ("CC-400", "10.02", "19"),
        ("CC-200", "99.90", "7"),
        ("CC-310", "10.03", "19"),
        ("CC-400", "10.02", "19"),
        ("CC-100", "-37.50", "7"),
        ("CC-310", "10.03", "19"),
        ("CC-400", "10.02", "19"),
        ("CC-200", "18.00", "0"),
    ]
    EXPECTED = {
        "period": "2026-04",
        "rows": [
            {"cost_centre": "CC-100", "entries": 2, "net": "212.50", "tax": "44.87", "gross": "257.37"},
            {"cost_centre": "CC-200", "entries": 2, "net": "117.90", "tax": "6.99", "gross": "124.89"},
            {"cost_centre": "CC-310", "entries": 3, "net": "30.09", "tax": "5.73", "gross": "35.82"},
            {"cost_centre": "CC-400", "entries": 3, "net": "30.06", "tax": "5.70", "gross": "35.76"},
        ],
        "totals": {"entries": 10, "net": "390.55", "tax": "63.29", "gross": "453.84"},
    }

    def test_whole_report(self):
        self.assertEqual(report_for(self.LINES), self.EXPECTED)

    def test_rows_are_sorted_by_cost_centre_code(self):
        codes = [row["cost_centre"] for row in report_for(self.LINES)["rows"]]
        self.assertEqual(codes, ["CC-100", "CC-200", "CC-310", "CC-400"])

    def test_totals_are_the_sums_of_the_rows(self):
        report = report_for(self.LINES)
        self.assertEqual(report["totals"]["entries"], sum(row["entries"] for row in report["rows"]))
        for field in ("net", "tax", "gross"):
            self.assertEqual(
                cents(report["totals"][field]),
                sum(cents(row[field]) for row in report["rows"]),
                f"totals.{field} is not the sum of the rows",
            )

    def test_gross_is_net_plus_tax_in_every_row(self):
        for row in report_for(self.LINES)["rows"]:
            self.assertEqual(cents(row["gross"]), cents(row["net"]) + cents(row["tax"]), row["cost_centre"])

    def test_order_of_the_entries_does_not_matter(self):
        self.assertEqual(report_for(list(reversed(self.LINES))), self.EXPECTED)

    def test_amounts_are_strings_with_two_decimals(self):
        report = report_for([("CC-100", "12345.60", "0"), ("CC-200", "-12.50", "19")])
        self.assertEqual(
            report["rows"],
            [
                {"cost_centre": "CC-100", "entries": 1, "net": "12345.60", "tax": "0.00", "gross": "12345.60"},
                {"cost_centre": "CC-200", "entries": 1, "net": "-12.50", "tax": "-2.38", "gross": "-14.88"},
            ],
        )
        self.assertEqual(report["totals"], {"entries": 2, "net": "12333.10", "tax": "-2.38", "gross": "12330.72"})

    def test_period_is_the_one_passed_in(self):
        self.assertEqual(report_for([("CC-100", "10.00", "19")], period="2025-12")["period"], "2025-12")

    def test_ledger_without_entries(self):
        self.assertEqual(
            report_for([]),
            {
                "period": "2026-04",
                "rows": [],
                "totals": {"entries": 0, "net": "0.00", "tax": "0.00", "gross": "0.00"},
            },
        )


if __name__ == "__main__":
    unittest.main()
