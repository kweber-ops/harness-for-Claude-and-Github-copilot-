"""A larger ledger, checked against the rules in docs/report-rules.md worked out in whole cents.

The ledger is generated arithmetically (no randomness), so every run sees the same entries.
"""

import tempfile
import unittest
from pathlib import Path

from costreport import build_report, load_ledger

HEADER = "entry_id,date,cost_centre,description,net,vat_rate\n"
PERIOD = "2026-05"
COST_CENTRES = ["CC-640", "CC-120", "CC-305", "CC-210", "CC-500", "CC-415"]
VAT_RATES = [19, 7, 19, 0, 19, 7, 19]


def amount(value_in_cents):
    sign = "-" if value_in_cents < 0 else ""
    return f"{sign}{abs(value_in_cents) // 100}.{abs(value_in_cents) % 100:02d}"


def generated_entries(count=120):
    """(cost_centre, net in cents, vat rate in percent) for `count` entries; every 11th is a credit note."""
    entries = []
    for number in range(1, count + 1):
        net = 500 + (number * 7919) % 60000
        vat_rate = VAT_RATES[number % len(VAT_RATES)]
        if number % 11 == 0 and vat_rate != 0:
            net = -net
        entries.append((COST_CENTRES[(number * 5) % len(COST_CENTRES)], net, vat_rate))
    return entries


def booked_tax(net, vat_rate):
    """Tax in cents for one entry: net * rate / 100, half a cent rounded away from zero."""
    whole, remainder = divmod(abs(net) * vat_rate, 100)
    if remainder * 2 >= 100:
        whole += 1
    return -whole if net < 0 else whole


def expected_report(entries):
    sums = {}
    for cost_centre, net, vat_rate in entries:
        row = sums.setdefault(cost_centre, {"entries": 0, "net": 0, "tax": 0})
        row["entries"] += 1
        row["net"] += net
        row["tax"] += booked_tax(net, vat_rate)
    rows = [
        {
            "cost_centre": cost_centre,
            "entries": row["entries"],
            "net": amount(row["net"]),
            "tax": amount(row["tax"]),
            "gross": amount(row["net"] + row["tax"]),
        }
        for cost_centre, row in sorted(sums.items())
    ]
    net = sum(row["net"] for row in sums.values())
    tax = sum(row["tax"] for row in sums.values())
    return {
        "period": PERIOD,
        "rows": rows,
        "totals": {
            "entries": sum(row["entries"] for row in sums.values()),
            "net": amount(net),
            "tax": amount(tax),
            "gross": amount(net + tax),
        },
    }


def built_report(entries):
    lines = [
        f"G-{number:04d},{PERIOD}-{1 + number % 28:02d},{cost_centre},Generated entry {number},{amount(net)},{vat_rate}\n"
        for number, (cost_centre, net, vat_rate) in enumerate(entries, start=1)
    ]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "ledger.csv"
        path.write_text(HEADER + "".join(lines), encoding="utf-8")
        return build_report(load_ledger(path), period=PERIOD)


class GeneratedLedgerTest(unittest.TestCase):
    maxDiff = None

    def test_report_for_120_entries(self):
        entries = generated_entries()
        self.assertEqual(built_report(entries), expected_report(entries))

    def test_report_for_the_first_30_entries(self):
        entries = generated_entries(30)
        self.assertEqual(built_report(entries), expected_report(entries))

    def test_every_cost_centre_gets_a_row(self):
        report = built_report(generated_entries())
        self.assertEqual([row["cost_centre"] for row in report["rows"]], sorted(COST_CENTRES))
        self.assertEqual(sum(row["entries"] for row in report["rows"]), 120)


if __name__ == "__main__":
    unittest.main()
