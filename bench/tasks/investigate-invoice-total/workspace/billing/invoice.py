"""Invoice assembly, and quotes for a price before an invoice exists."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .currency import decimal_places
from .discounts import Discount
from .errors import InvalidInvoice
from .items import LineItem
from .tax import TaxLine
from .totals import calculate


@dataclass(frozen=True)
class Invoice:
    """A calculated invoice. Every amount is a Decimal in `currency`."""

    currency: str
    items: tuple[LineItem, ...]
    discounts: tuple[Discount, ...]
    line_amounts: tuple[Decimal, ...]
    subtotal: Decimal
    discount_total: Decimal
    net_total: Decimal
    tax_lines: tuple[TaxLine, ...]
    tax_total: Decimal
    total: Decimal


def _checked(
    items: Iterable[LineItem], discounts: Iterable[Discount], currency: str
) -> tuple[tuple[LineItem, ...], tuple[Discount, ...]]:
    items = tuple(items)
    discounts = tuple(discounts)
    if not items:
        raise InvalidInvoice("an invoice needs at least one line")
    for item in items:
        if not isinstance(item, LineItem):
            raise InvalidInvoice(f"not a line item: {item!r}")
    decimal_places(currency)  # refuses currencies we do not invoice in
    return items, discounts


def build_invoice(items: Iterable[LineItem], discounts: Iterable[Discount] = (), currency: str = "EUR") -> Invoice:
    """Calculate an invoice for the given lines and invoice discounts."""
    items, discounts = _checked(items, discounts, currency)
    totals = calculate(items, discounts, currency)
    return Invoice(
        currency=currency,
        items=items,
        discounts=discounts,
        line_amounts=totals.line_amounts,
        subtotal=totals.subtotal,
        discount_total=totals.discount_total,
        net_total=totals.net_total,
        tax_lines=totals.tax_lines,
        tax_total=totals.tax_total,
        total=totals.total,
    )


def quote_total(items: Iterable[LineItem], discounts: Iterable[Discount] = (), currency: str = "EUR") -> Decimal:
    """The total an invoice for these lines and discounts would have, without assembling the invoice."""
    items, discounts = _checked(items, discounts, currency)
    return calculate(items, discounts, currency).total
