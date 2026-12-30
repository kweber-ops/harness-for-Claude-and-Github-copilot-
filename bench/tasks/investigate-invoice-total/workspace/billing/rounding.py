"""Rounding to a currency's minor unit, and splitting an amount without losing any of it."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from .currency import minor_unit
from .decimals import ZERO


def round_money(amount: Decimal, currency: str) -> Decimal:
    """Round half up to the currency's decimal places."""
    return amount.quantize(minor_unit(currency), rounding=ROUND_HALF_UP)


def spread(amount: Decimal, weights: list[Decimal], currency: str) -> list[Decimal]:
    """Split amount over the weights in proportion to them, by largest remainder.

    Every share is first the exact proportional share rounded down to whole minor units. The
    minor units that are then missing go, one each, to the shares that lost most in that
    rounding; equal losses are served in list order. The shares always add up to amount.
    The weights must not all be zero unless amount is zero.
    """
    if not amount:
        return [ZERO for _ in weights]
    unit = Fraction(minor_unit(currency))
    total = Fraction(sum(weights, ZERO))
    exact = [Fraction(amount) * Fraction(weight) / total / unit for weight in weights]
    shares = [int(share) for share in exact]
    missing = int(Fraction(amount) / unit) - sum(shares)
    most_lost_first = sorted(range(len(shares)), key=lambda index: (shares[index] - exact[index], index))
    for index in most_lost_first[:missing]:
        shares[index] += 1
    return [minor_unit(currency) * share for share in shares]
