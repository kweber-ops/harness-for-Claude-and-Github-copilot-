"""The currencies we invoice in: their decimal places and how amounts are shown."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .errors import UnknownCurrency

DECIMAL_PLACES = {"EUR": 2, "USD": 2, "GBP": 2, "JPY": 0}


def decimal_places(currency: str) -> int:
    try:
        return DECIMAL_PLACES[currency]
    except KeyError:
        raise UnknownCurrency(f"unsupported currency: {currency!r}") from None


def minor_unit(currency: str) -> Decimal:
    """The smallest amount of the currency: 0.01 for EUR, 1 for JPY."""
    return Decimal(1).scaleb(-decimal_places(currency))


def format_money(amount: Decimal, currency: str) -> str:
    """Thousands separators, the currency's decimal places, then the code: "1,234.50 EUR"."""
    shown = amount.quantize(minor_unit(currency), rounding=ROUND_HALF_UP)
    return f"{shown:,f} {currency}"
