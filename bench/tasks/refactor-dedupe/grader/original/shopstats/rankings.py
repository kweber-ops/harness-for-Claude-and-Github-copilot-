# grader copy: everything below this line is the file exactly as the task starts
"""Rankings for the weekly shop report.

Both rankings read a list of order lines. An order line is a dict with these keys:

    customer    customer number, for example "C-1042"
    sku         product code, for example "TEA-1"
    quantity    whole number of units; negative on a refund line
    unit_cents  price of one unit in cents
"""

from __future__ import annotations


def top_customers(
    lines: list[dict], limit: int | None = None, minimum: int = 0
) -> list[dict]:
    """Rank customers by net revenue.

    Returns one dict per listed customer, best first, with the keys ``rank`` (1 for
    the best), ``customer``, ``revenue_cents`` and ``lines`` (the number of order
    lines that were counted).

    * Customer numbers are compared after removing surrounding whitespace and
      converting to upper case, and are reported in that form. Lines with a blank
      customer number are skipped.
    * Lines with a quantity of zero are skipped.
    * Refund lines (negative quantity) are counted: they reduce the customer's
      revenue.
    * A customer is listed when their revenue is at least ``minimum``. A customer
      none of whose lines were counted is never listed.
    * Customers with equal revenue are ordered by customer number (plain string
      comparison).
    * ``limit`` keeps the first ``limit`` rows and ``None`` keeps them all. A
      negative ``limit`` raises ``ValueError``.

    ``lines`` is not modified.
    """
    if limit is not None and limit < 0:
        raise ValueError("limit must not be negative")
    revenue = {}
    counted = {}
    for line in lines:
        key = line["customer"].strip().upper()
        if not key:
            continue
        quantity = line["quantity"]
        if quantity == 0:
            continue
        revenue[key] = revenue.get(key, 0) + quantity * line["unit_cents"]
        counted[key] = counted.get(key, 0) + 1
    ranked = [key for key in revenue if revenue[key] >= minimum]
    ranked.sort(key=lambda key: (-revenue[key], key))
    if limit is not None:
        ranked = ranked[:limit]
    rows = []
    for position, key in enumerate(ranked, start=1):
        rows.append(
            {
                "rank": position,
                "customer": key,
                "revenue_cents": revenue[key],
                "lines": counted[key],
            }
        )
    return rows


def top_products(
    lines: list[dict], limit: int | None = None, minimum: int = 0
) -> list[dict]:
    """Rank products by gross revenue.

    Returns one dict per listed product, best first, with the keys ``rank`` (1 for
    the best), ``sku``, ``revenue_cents`` and ``lines`` (the number of order lines
    that were counted).

    * SKUs are compared after removing surrounding whitespace and converting to
      upper case, and are reported in that form. Lines with a blank SKU are skipped.
    * Lines with a quantity of zero are skipped.
    * Refund lines (negative quantity) are skipped as well: they do not reduce a
      product's revenue.
    * A product is listed when its revenue is more than ``minimum``. A product none
      of whose lines were counted is never listed.
    * Products with equal revenue are listed in the order in which their first
      counted line appears in ``lines``.
    * ``limit`` keeps the first ``limit`` rows and ``None`` keeps them all. A
      negative ``limit`` raises ``ValueError``.

    ``lines`` is not modified.
    """
    if limit is not None and limit < 0:
        raise ValueError("limit must not be negative")
    revenue = {}
    counted = {}
    for line in lines:
        key = line["sku"].strip().upper()
        if not key:
            continue
        quantity = line["quantity"]
        if quantity <= 0:
            continue
        revenue[key] = revenue.get(key, 0) + quantity * line["unit_cents"]
        counted[key] = counted.get(key, 0) + 1
    ranked = [key for key in revenue if revenue[key] > minimum]
    ranked.sort(key=lambda key: -revenue[key])
    if limit is not None:
        ranked = ranked[:limit]
    rows = []
    for position, key in enumerate(ranked, start=1):
        rows.append(
            {
                "rank": position,
                "sku": key,
                "revenue_cents": revenue[key],
                "lines": counted[key],
            }
        )
    return rows
