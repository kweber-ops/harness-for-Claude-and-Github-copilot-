"""Ledger entries as the finance system exports them."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class Entry:
    entry_id: str
    date: str
    cost_centre: str
    description: str
    net: Decimal
    vat_rate: Decimal  # in percent, e.g. Decimal("19")


def load_ledger(path: str | Path) -> list[Entry]:
    """Read a ledger export (CSV with a header row) and return its entries in file order."""
    with open(path, newline="", encoding="utf-8") as handle:
        return [
            Entry(
                entry_id=row["entry_id"],
                date=row["date"],
                cost_centre=row["cost_centre"],
                description=row["description"],
                net=Decimal(row["net"]),
                vat_rate=Decimal(row["vat_rate"]),
            )
            for row in csv.DictReader(handle)
        ]
