# shopstats

Rankings for the weekly shop report.

    from shopstats import top_customers, top_products

    top_customers(lines, limit=10)
    top_products(lines, limit=10, minimum=5000)

Both functions take a list of order lines. An order line is a dict:

| key          | meaning                                           |
|--------------|---------------------------------------------------|
| `customer`   | customer number, for example `C-1042`             |
| `sku`        | product code, for example `TEA-1`                 |
| `quantity`   | whole number of units; negative on a refund line  |
| `unit_cents` | price of one unit in cents                        |

The exact rules of each ranking are written down in the docstrings in `shopstats/rankings.py`.

Run the tests with:

    python3 -m unittest discover -s tests
