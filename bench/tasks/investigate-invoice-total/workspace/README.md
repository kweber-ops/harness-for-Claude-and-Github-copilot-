# billing

Invoice calculation for the shop and the back office: line items, discounts, tax, totals. All
amounts are `decimal.Decimal`; floats are refused.

The calculation rules are written down in [docs/RULES.md](docs/RULES.md).

## In Python

```python
from billing import FixedDiscount, LineItem, PercentDiscount, build_invoice

invoice = build_invoice(
    [
        LineItem("Consulting", quantity="2.5", unit_price="120.00", tax_rate="19"),
        LineItem("Handbook", quantity=3, unit_price="12.90", tax_rate="7"),
        LineItem("Licence", quantity=1, unit_price="49.90", tax_rate="19"),
    ],
    discounts=[PercentDiscount("10"), FixedDiscount("5.00")],
    currency="EUR",
)
invoice.total  # Decimal("406.12")
```

Quantities, prices, rates and discounts are given as `Decimal`, `int` or string. `currency` is
one of EUR, USD, GBP and JPY, and `discounts` may be left out.

An invoice has these figures:

| Attribute        | Meaning |
|------------------|---------|
| `subtotal`       | sum of the line amounts, before any discount |
| `discount_total` | everything the discounts took off |
| `net_total`      | subtotal minus discount total |
| `tax_lines`      | one `TaxLine` per tax rate, lowest rate first, each with `rate` (percent), `taxable` (net amount taxed at that rate) and `tax` |
| `tax_total`      | sum of the tax of all tax lines |
| `total`          | net total plus tax total |

`quote_total(items, discounts, currency)` takes the same arguments as `build_invoice` and returns
only the total, for showing a price before an invoice is written. It is always the total the
invoice would have.

`summarize(invoices)` adds up several invoices of one currency. The result has `count`,
`net_total`, `tax_by_rate` (a dict from tax rate to the tax of that rate, summed over the
invoices), `tax_total` and `total`.

`format_money(amount, currency)` gives the display form, for example `"1,234.50 EUR"`.

## On the command line

Invoices can be read from JSON files:

```json
{
  "currency": "EUR",
  "lines": [
    {"description": "Consulting", "quantity": "2.5", "unit_price": "120.00", "tax_rate": "19"},
    {"description": "Handbook", "quantity": 3, "unit_price": "12.90", "tax_rate": "7"},
    {"description": "Licence", "quantity": 1, "unit_price": "49.90", "tax_rate": "19"}
  ],
  "discounts": [
    {"type": "percent", "value": "10"},
    {"type": "fixed", "value": "5.00"}
  ]
}
```

    $ python3 -m billing examples/workshop.json
    Invoice (EUR)
      2.5 x Consulting @ 120.00             300.00 EUR
      3 x Handbook @ 12.90                   38.70 EUR
      1 x Licence @ 49.90                    49.90 EUR
    Subtotal                                388.60 EUR
    Discount                                -43.86 EUR
    Net                                     344.74 EUR
    Tax 7%                                    2.40 EUR
    Tax 19%                                  58.98 EUR
    Total                                   406.12 EUR

    $ python3 -m billing --summary examples/workshop.json examples/books.json
    Summary of 2 invoice(s) (EUR)
    Net                                     385.44 EUR
    Tax 7%                                    4.91 EUR
    Tax 19%                                  59.91 EUR
    Total                                   450.26 EUR

Run the command from this directory, or from anywhere with this directory on `PYTHONPATH`.

## Tests

The tests use only the standard library. Run them from this directory with:

    python3 -m unittest discover -s tests
