"""Invoice line items."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .decimals import to_decimal
from .errors import InvalidLine
from .rounding import round_money


@dataclass(frozen=True)
class LineItem:
    """One position of an invoice: quantity x unit price, taxed at tax_rate percent.

    The three numbers may be given as Decimal, int or string; they are stored as Decimal.
    """

    description: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal

    def __post_init__(self) -> None:
        for field in ("quantity", "unit_price", "tax_rate"):
            value = to_decimal(getattr(self, field), f"{self.description}: {field}")
            object.__setattr__(self, field, value)
        if self.quantity <= 0:
            raise InvalidLine(f"{self.description}: the quantity must be greater than zero")
        if self.unit_price < 0:
            raise InvalidLine(f"{self.description}: the unit price must not be negative")
        if self.tax_rate < 0:
            raise InvalidLine(f"{self.description}: the tax rate must not be negative")

    def amount(self, currency: str) -> Decimal:
        """Quantity x unit price in the given currency."""
        return round_money(self.quantity * self.unit_price, currency)
