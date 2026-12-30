"""Errors raised for input the billing rules do not allow."""


class BillingError(Exception):
    """Base class of every error this package raises."""


class InvalidLine(BillingError):
    """A line item with an impossible quantity, price or tax rate."""


class InvalidDiscount(BillingError):
    """A discount that the rules do not allow on this invoice."""


class InvalidInvoice(BillingError):
    """An invoice that cannot be built at all."""


class UnknownCurrency(BillingError):
    """A currency we do not invoice in."""


class CurrencyMismatch(BillingError):
    """Invoices in different currencies were combined."""
