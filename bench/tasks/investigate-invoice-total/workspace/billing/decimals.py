"""Turning input into Decimal. Floats are refused: they bring binary rounding noise with them."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from .errors import BillingError

ZERO = Decimal(0)
HUNDRED = Decimal(100)


def to_decimal(value: object, what: str) -> Decimal:
    """Accept a Decimal, an int or a decimal string such as "19.5"; `what` names the value in errors."""
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, bool) or not isinstance(value, (int, str)):
        raise BillingError(f"{what}: expected a Decimal, an int or a string, got {type(value).__name__}")
    else:
        try:
            number = Decimal(value)
        except InvalidOperation:
            raise BillingError(f"{what}: not a number: {value!r}") from None
    if not number.is_finite():
        raise BillingError(f"{what}: not a finite number: {value!r}")
    return number
