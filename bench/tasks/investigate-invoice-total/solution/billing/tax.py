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
    per tax rate, lowest rate first. The tax of a rate is worked out once, on the sum of the
    net amounts taxed at that rate, and rounded once (docs/RULES.md, step 4); rounding it line
    by line gives a different result as soon as several lines share a rate.
    """
    taxable: dict[Decimal, Decimal] = {}
    for rate, net in lines:
        taxable[rate] = taxable.get(rate, ZERO) + net
    return tuple(
        TaxLine(rate, amount, round_money(amount * rate / HUNDRED, currency))
        for rate, amount in sorted(taxable.items())
    )
