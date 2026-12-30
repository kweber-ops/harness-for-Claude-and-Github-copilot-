"""Reading invoices from JSON (the format is shown in the README)."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from .discounts import Discount, FixedDiscount, PercentDiscount
from .errors import InvalidDiscount, InvalidInvoice
from .invoice import Invoice, build_invoice
from .items import LineItem


def _discount(row: dict) -> Discount:
    kind = row.get("type")
    if kind == "percent":
        return PercentDiscount(row["value"])
    if kind == "fixed":
        return FixedDiscount(row["value"])
    raise InvalidDiscount(f"unknown discount type: {kind!r}")


def invoice_from_dict(data: dict) -> Invoice:
    """Build an invoice from the decoded JSON form."""
    try:
        items = [
            LineItem(row["description"], row["quantity"], row["unit_price"], row["tax_rate"])
            for row in data["lines"]
        ]
        discounts = [_discount(row) for row in data.get("discounts", [])]
    except KeyError as missing:
        raise InvalidInvoice(f"missing field: {missing}") from None
    return build_invoice(items, discounts, data.get("currency", "EUR"))


def load_invoice(path: str | Path) -> Invoice:
    """Read one invoice from a JSON file. Numbers with a fraction are read as Decimal, never as float."""
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle, parse_float=Decimal)
    return invoice_from_dict(data)
