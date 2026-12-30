# Report rules

These are the rules the finance system applies when it produces the monthly cost-centre
report. `costreport.build_report` has to give the same result for the same ledger.

## Input

A ledger export is a CSV file with a header row and one line per ledger entry.

| Column        | Meaning                                                               |
|---------------|-----------------------------------------------------------------------|
| `entry_id`    | Unique id of the entry                                                |
| `date`        | Booking date, `YYYY-MM-DD`                                            |
| `cost_centre` | Cost-centre code, for example `CC-200`                                |
| `description` | Free text                                                             |
| `net`         | Net amount in euros with two decimals; negative for credit notes      |
| `vat_rate`    | VAT rate in percent as a whole number, for example `19`, `7` or `0`   |

One export holds one month. Every entry in the file goes into the report.

## Calculation

1. **Tax per entry.** VAT is booked entry by entry: `tax = net × vat_rate / 100`, rounded to
   whole cents as soon as it is calculated. Exactly half a cent is rounded away from zero, so
   0.875 becomes 0.88 and -0.875 becomes -0.88.
2. **Gross per entry.** `gross = net + tax`, with the rounded tax.
3. **Rows.** The report has one row for every cost centre that has at least one entry.
   `entries` is the number of entries of that cost centre, and `net`, `tax` and `gross` are
   the sums of its entries' net, tax and gross. Rows are sorted by cost-centre code in
   ascending order.
4. **Totals.** `totals` holds the sums of `entries`, `net`, `tax` and `gross` over all rows.

A ledger without entries gives an empty `rows` list and totals of zero.

## Output

`build_report(entries, period)` returns a dict with the keys `period`, `rows` and `totals`.
`period` is the month the caller passed in, as `YYYY-MM`. Every amount is a string with
exactly two decimals, no thousands separator and a leading minus sign when it is negative,
for example `"1850.00"`, `"0.00"` and `"-23.80"`. `entries` is an integer.

## Example

A ledger for January 2026 with five entries:

| Entry | Cost centre | Net    | VAT rate | Tax   | Gross  |
|-------|-------------|--------|----------|-------|--------|
| E-1   | CC-200      | 24.99  | 19       | 4.75  | 29.74  |
| E-2   | CC-100      | 12.50  | 7        | 0.88  | 13.38  |
| E-3   | CC-200      | 24.99  | 19       | 4.75  | 29.74  |
| E-4   | CC-200      | 13.35  | 19       | 2.54  | 15.89  |
| E-5   | CC-200      | -20.00 | 19       | -3.80 | -23.80 |

The report for it:

```json
{
  "period": "2026-01",
  "rows": [
    {"cost_centre": "CC-100", "entries": 1, "net": "12.50", "tax": "0.88", "gross": "13.38"},
    {"cost_centre": "CC-200", "entries": 4, "net": "43.33", "tax": "8.24", "gross": "51.57"}
  ],
  "totals": {"entries": 5, "net": "55.83", "tax": "9.12", "gross": "64.95"}
}
```
