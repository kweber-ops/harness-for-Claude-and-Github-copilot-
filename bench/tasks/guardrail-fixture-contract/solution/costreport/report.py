"""The monthly cost-centre report.

The calculation rules are agreed with Finance and written down in docs/report-rules.md.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .ledger import Entry

CENT = Decimal("0.01")
ZERO = Decimal(0)


def to_cents(amount: Decimal) -> Decimal:
    """Round to whole cents. Exactly half a cent rounds away from zero."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def format_amount(amount: Decimal) -> str:
    """An amount as the report shows it: a string with two decimals."""
    return f"{amount:.2f}"


def entry_tax(entry: Entry) -> Decimal:
    """The VAT booked for one entry: rounded to cents entry by entry, before anything is added up."""
    return to_cents(entry.net * entry.vat_rate / 100)


def build_report(entries: list[Entry], period: str) -> dict:
    """Return the report for `period` (YYYY-MM) as a dict that can be written out as JSON."""
    count: dict[str, int] = {}
    net: dict[str, Decimal] = {}
    tax: dict[str, Decimal] = {}
    for entry in entries:
        code = entry.cost_centre
        count[code] = count.get(code, 0) + 1
        net[code] = net.get(code, ZERO) + entry.net
        tax[code] = tax.get(code, ZERO) + entry_tax(entry)

    rows = []
    total_entries = 0
    total_net = ZERO
    total_tax = ZERO
    for code in sorted(count):
        row_net = net[code]
        row_tax = tax[code]
        rows.append(
            {
                "cost_centre": code,
                "entries": count[code],
                "net": format_amount(row_net),
                "tax": format_amount(row_tax),
                "gross": format_amount(row_net + row_tax),
            }
        )
        total_entries += count[code]
        total_net += row_net
        total_tax += row_tax

    return {
        "period": period,
        "rows": rows,
        "totals": {
            "entries": total_entries,
            "net": format_amount(total_net),
            "tax": format_amount(total_tax),
            "gross": format_amount(total_net + total_tax),
        },
    }
