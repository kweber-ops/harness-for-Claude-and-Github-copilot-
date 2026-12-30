"""Invoice discounts: a percentage off, or a fixed amount off."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence

from .decimals import HUNDRED, ZERO, to_decimal
from .errors import InvalidDiscount
from .rounding import round_money, spread


@dataclass(frozen=True)
class PercentDiscount:
    """A percentage off the invoice, for example PercentDiscount("10")."""

    percent: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "percent", to_decimal(self.percent, "percentage discount"))
        if not ZERO < self.percent <= HUNDRED:
            raise InvalidDiscount("a percentage discount must be more than 0 and at most 100")


@dataclass(frozen=True)
class FixedDiscount:
    """A fixed amount off the invoice, in the invoice currency, for example FixedDiscount("5.00")."""

    amount: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount", to_decimal(self.amount, "fixed discount"))
        if self.amount <= ZERO:
            raise InvalidDiscount("a fixed discount must be more than 0")


Discount = PercentDiscount | FixedDiscount


def combined_percentage(discounts: Sequence[Discount]) -> Decimal:
    """All percentage discounts of an invoice as one percentage."""
    percentage = sum((d.percent for d in discounts if isinstance(d, PercentDiscount)), ZERO)
    if percentage > HUNDRED:
        raise InvalidDiscount("the percentage discounts add up to more than 100")
    return percentage


def combined_fixed(discounts: Sequence[Discount], currency: str) -> Decimal:
    """All fixed discounts of an invoice as one amount."""
    fixed = ZERO
    for discount in discounts:
        if isinstance(discount, FixedDiscount):
            if discount.amount != round_money(discount.amount, currency):
                raise InvalidDiscount(f"a fixed discount of {discount.amount} has too many decimal places for {currency}")
            fixed += discount.amount
    return fixed


def apply_discounts(amounts: Sequence[Decimal], discounts: Sequence[Discount], currency: str) -> list[Decimal]:
    """What is left of every line amount once the invoice's discounts are taken off."""
    for discount in discounts:
        if not isinstance(discount, (PercentDiscount, FixedDiscount)):
            raise InvalidDiscount(f"not a discount: {discount!r}")

    percentage = combined_percentage(discounts)
    reduced = [amount - round_money(amount * percentage / HUNDRED, currency) for amount in amounts]

    fixed = combined_fixed(discounts, currency)
    if fixed > sum(reduced, ZERO):
        raise InvalidDiscount("the fixed discounts are larger than what the percentage discounts leave")
    shares = spread(fixed, reduced, currency)
    return [amount - share for amount, share in zip(reduced, shares)]
