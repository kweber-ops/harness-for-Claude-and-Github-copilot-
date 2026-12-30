"""The figures of an invoice, worked out in the order of docs/RULES.md."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence

from .decimals import ZERO
from .discounts import Discount, apply_discounts
from .items import LineItem
from .tax import TaxLine, tax_breakdown


@dataclass(frozen=True)
class Totals:
    line_amounts: tuple[Decimal, ...]
    subtotal: Decimal
    discount_total: Decimal
    net_total: Decimal
    tax_lines: tuple[TaxLine, ...]
    tax_total: Decimal
    total: Decimal


def calculate(items: Sequence[LineItem], discounts: Sequence[Discount], currency: str) -> Totals:
    amounts = [item.amount(currency) for item in items]
    nets = apply_discounts(amounts, discounts, currency)
    tax_lines = tax_breakdown(((item.tax_rate, net) for item, net in zip(items, nets)), currency)

    subtotal = sum(amounts, ZERO)
    net_total = sum(nets, ZERO)
    tax_total = sum((line.tax for line in tax_lines), ZERO)
    return Totals(
        line_amounts=tuple(amounts),
        subtotal=subtotal,
        discount_total=subtotal - net_total,
        net_total=net_total,
        tax_lines=tax_lines,
        tax_total=tax_total,
        total=net_total + tax_total,
    )
