"""Tax per rate."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .decimals import HUNDRED, ZERO
from .rounding import round_money


@dataclass(frozen=True)
class TaxLine:
    """The tax of one rate: `taxable` is the net amount that is taxed at `rate` percent."""

    rate: Decimal
    taxable: Decimal
    tax: Decimal


def tax_breakdown(lines: Iterable[tuple[Decimal, Decimal]], currency: str) -> tuple[TaxLine, ...]:
    """Work out the tax of an invoice.

    `lines` holds one (tax rate, net amount) pair per invoice line. The result has one TaxLine
    per tax rate, lowest rate first.
    """
    taxable: dict[Decimal, Decimal] = {}
    tax: dict[Decimal, Decimal] = {}
    for rate, net in lines:
        taxable[rate] = taxable.get(rate, ZERO) + net
        tax[rate] = tax.get(rate, ZERO) + round_money(net * rate / HUNDRED, currency)
    return tuple(TaxLine(rate, taxable[rate], tax[rate]) for rate in sorted(taxable))
