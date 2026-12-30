"""Plain-text output for one invoice, and summaries over several invoices."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .currency import format_money
from .decimals import ZERO
from .errors import CurrencyMismatch, InvalidInvoice
from .invoice import Invoice

LABEL_WIDTH = 34
AMOUNT_WIDTH = 16


@dataclass(frozen=True)
class Summary:
    """The figures of several invoices in one currency, added up."""

    currency: str
    count: int
    net_total: Decimal
    tax_by_rate: dict[Decimal, Decimal]
    tax_total: Decimal
    total: Decimal


def summarize(invoices: Iterable[Invoice]) -> Summary:
    invoices = list(invoices)
    if not invoices:
        raise InvalidInvoice("there is nothing to summarize")
    currency = invoices[0].currency
    if any(invoice.currency != currency for invoice in invoices):
        raise CurrencyMismatch("a summary needs invoices in one currency")

    tax_by_rate: dict[Decimal, Decimal] = {}
    for invoice in invoices:
        for line in invoice.tax_lines:
            tax_by_rate[line.rate] = tax_by_rate.get(line.rate, ZERO) + line.tax
    return Summary(
        currency=currency,
        count=len(invoices),
        net_total=sum((invoice.net_total for invoice in invoices), ZERO),
        tax_by_rate=dict(sorted(tax_by_rate.items())),
        tax_total=sum((invoice.tax_total for invoice in invoices), ZERO),
        total=sum((invoice.total for invoice in invoices), ZERO),
    )


def _plain(number: Decimal) -> str:
    """A Decimal without trailing zeros and without an exponent: 19.0 -> "19", 7.50 -> "7.5"."""
    return f"{number.normalize():f}"


def _row(label: str, amount: Decimal, currency: str) -> str:
    return f"{label:<{LABEL_WIDTH}}{format_money(amount, currency):>{AMOUNT_WIDTH}}\n"


def render_invoice(invoice: Invoice) -> str:
    currency = invoice.currency
    text = f"Invoice ({currency})\n"
    for item, amount in zip(invoice.items, invoice.line_amounts):
        label = f"  {_plain(item.quantity)} x {item.description} @ {item.unit_price}"
        text += _row(label, amount, currency)
    text += _row("Subtotal", invoice.subtotal, currency)
    if invoice.discounts:
        text += _row("Discount", -invoice.discount_total, currency)
    text += _row("Net", invoice.net_total, currency)
    for line in invoice.tax_lines:
        text += _row(f"Tax {_plain(line.rate)}%", line.tax, currency)
    text += _row("Total", invoice.total, currency)
    return text


def render_summary(summary: Summary) -> str:
    currency = summary.currency
    text = f"Summary of {summary.count} invoice(s) ({currency})\n"
    text += _row("Net", summary.net_total, currency)
    for rate, tax in summary.tax_by_rate.items():
        text += _row(f"Tax {_plain(rate)}%", tax, currency)
    text += _row("Total", summary.total, currency)
    return text
