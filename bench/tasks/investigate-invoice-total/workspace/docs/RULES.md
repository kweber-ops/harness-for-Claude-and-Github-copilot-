# Billing rules

How an invoice is calculated. These rules are agreed with Finance. The `billing` package
implements them, and nothing else decides what a customer is charged.

## Terms

- Every invoice is in one **currency**. A currency has a fixed number of decimal places: EUR,
  USD and GBP have 2, JPY has 0. The smallest amount of a currency (0.01 EUR, 1 JPY) is its
  **minor unit**.
- **Rounded**, where nothing else is said, means: rounded to the decimal places of the invoice
  currency, half up. A value exactly half way between two amounts goes to the higher one:
  0.125 EUR becomes 0.13 EUR, 2.5 JPY becomes 3 JPY. No amount in these rules is ever negative.
- All arithmetic is exact decimal arithmetic. Nothing is rounded except where a rule below says
  so.

## The calculation

The steps are carried out in this order.

### 1. Line amounts

    line amount = quantity × unit price, rounded

The quantity is greater than zero and may have decimals (2.5 hours). The unit price is zero or
more and may have more decimal places than the currency (0.0375 EUR per text message).

    subtotal = sum of all line amounts

### 2. Percentage discounts

Percentage discounts are taken off first. If an invoice has several, the percentages are added
up (10 % and 5 % make 15 %); together they may not be more than 100 %. Every line is reduced on
its own:

    percentage discount of a line = line amount × percentage / 100, rounded

### 3. Fixed discounts

Fixed discounts are taken off after the percentage discounts, in whatever order the discounts
are listed on the invoice. A fixed discount is an amount in the invoice currency with no more
decimal places than the currency has. If an invoice has several, the amounts are added up;
together they may not be more than what step 2 has left of all lines.

The fixed discount is spread over the lines in proportion to what step 2 has left of each line:

    exact share of a line = fixed discount × (rest of the line after step 2)
                                           / (rest of all lines after step 2)

Exact shares are usually not whole minor units, so the shares are settled like this:

1. Every exact share is rounded **down** to the decimal places of the currency.
2. The minor units that are now missing from the fixed discount are handed out one at a time:
   the first to the line whose share lost the most in (1), the next to the line that lost the
   second most, and so on. Lines that lost exactly the same are served in the order in which
   they stand on the invoice.

After that:

    line net = line amount − percentage discount of the line − share of the fixed discount

### 4. Tax

Every line has a tax rate in percent. All lines with the same rate form one tax group, wherever
they stand on the invoice; 19 and 19.0 are the same rate. For every tax group:

    taxable amount = sum of the line nets of the group
    tax            = taxable amount × rate / 100, rounded

Tax is worked out once per rate, on the taxable amount of the whole group. It is not worked out
line by line.

### 5. Totals

    net total      = sum of all line nets
    discount total = subtotal − net total
    tax total      = sum of the tax of all tax groups
    total          = net total + tax total

## Worked example

An invoice in EUR with a 10 % discount and a fixed discount of 5.00:

| Line       | Quantity | Unit price | Tax rate |
|------------|----------|------------|----------|
| Consulting | 2.5      | 120.00     | 19 %     |
| Handbook   | 3        | 12.90      | 7 %      |
| Licence    | 1        | 49.90      | 19 %     |

1. Line amounts: 300.00, 38.70 and 49.90. Subtotal 388.60.
2. 10 % of each line: 30.00, 3.87 and 4.99. That leaves 270.00, 34.83 and 44.91, together
   349.74.
3. Exact shares of the 5.00: 3.86001…, 0.49794… and 0.64204…. Rounded down: 3.86, 0.49 and 0.64,
   together 4.99, so one cent is missing. The Handbook line lost the most (0.00794…) and gets
   it. Shares: 3.86, 0.50 and 0.64. Line nets: 266.14, 34.33 and 44.27.
4. 7 %: taxable amount 34.33, tax 2.4031, rounded 2.40.
   19 %: taxable amount 266.14 + 44.27 = 310.41, tax 58.9779, rounded 58.98.
5. Net total 344.74, discount total 43.86, tax total 61.38, total 406.12.
