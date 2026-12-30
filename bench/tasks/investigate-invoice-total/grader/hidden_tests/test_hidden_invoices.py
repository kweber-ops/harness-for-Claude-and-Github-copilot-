"""Hidden tests for the billing package: invoices whose figures follow from docs/RULES.md.

Only the interface the README describes is used: LineItem, PercentDiscount, FixedDiscount,
build_invoice and the figures of an invoice, quote_total, summarize, and the command line.
Expected figures are literals, worked out from the rules independently of the package.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path

from billing import FixedDiscount, LineItem, PercentDiscount, build_invoice, quote_total, summarize

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def make_items(lines):
    """lines: (quantity, unit price, tax rate) or (description, quantity, unit price, tax rate)."""
    items = []
    for number, line in enumerate(lines, 1):
        description, quantity, price, rate = line if len(line) == 4 else (f"Line {number}", *line)
        items.append(LineItem(description, quantity, price, rate))
    return items


def make_discounts(discounts):
    return [PercentDiscount(value) if kind == "percent" else FixedDiscount(value) for kind, value in discounts]


def make_invoice(currency, lines, discounts=()):
    return build_invoice(make_items(lines), discounts=make_discounts(discounts), currency=currency)


def figures(invoice):
    return {
        "subtotal": invoice.subtotal,
        "discount_total": invoice.discount_total,
        "net_total": invoice.net_total,
        "tax_lines": [(line.rate, line.taxable, line.tax) for line in invoice.tax_lines],
        "tax_total": invoice.tax_total,
        "total": invoice.total,
    }


def decimals(expect):
    return {
        key: [tuple(D(part) for part in row) for row in value] if key == "tax_lines" else D(value)
        for key, value in expect.items()
    }


def invoice_json(currency, lines, discounts=()):
    return {
        "currency": currency,
        "lines": [
            {"description": description, "quantity": quantity, "unit_price": price, "tax_rate": rate}
            for description, quantity, price, rate in lines
        ],
        "discounts": [{"type": kind, "value": value} for kind, value in discounts],
    }


def run_billing(*args, cwd):
    """Run `python3 -m billing ARGS` in cwd; returns (exit status, stdout, stderr)."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "PYTHONPATH": str(PROJECT_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
    }
    proc = subprocess.run(
        [sys.executable, "-m", "billing", *args],
        cwd=cwd,
        input="",
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    return proc.returncode, proc.stdout, proc.stderr


# The invoice of the support ticket.
REPORTED_CURRENCY = "EUR"
REPORTED_LINES = [
    ("Envelopes C6 (pack of 50)", "8", "3.25", "19"),
    ("Desk organiser", "10", "7.50", "19"),
    ("Ballpoint pens (box of 10)", "8", "3.45", "19"),
    ("Crossword magazine", "4", "2.65", "7"),
    ("Road atlas", "2", "12.50", "7"),
]
REPORTED_DISCOUNTS = [("percent", "10")]
REPORTED_EXPECT = {
    "subtotal": "164.20",
    "discount_total": "16.42",
    "net_total": "147.78",
    "tax_lines": [("7", "32.04", "2.24"), ("19", "115.74", "21.99")],
    "tax_total": "24.23",
    "total": "172.01",
}

# Every expected figure below follows from docs/RULES.md, steps 1 to 5.
CASES = {
    "single_line": {
        "about": "one line, one rate",
        "currency": "EUR",
        "lines": [("1", "100.00", "19")],
        "discounts": [],
        "expect": {
            "subtotal": "100.00",
            "discount_total": "0.00",
            "net_total": "100.00",
            "tax_lines": [("19", "100.00", "19.00")],
            "tax_total": "19.00",
            "total": "119.00",
        },
    },
    "worked_example_of_the_rules": {
        "about": "the worked example at the end of docs/RULES.md",
        "currency": "EUR",
        "lines": [("2.5", "120.00", "19"), ("3", "12.90", "7"), ("1", "49.90", "19")],
        "discounts": [("percent", "10"), ("fixed", "5.00")],
        "expect": {
            "subtotal": "388.60",
            "discount_total": "43.86",
            "net_total": "344.74",
            "tax_lines": [("7", "34.33", "2.40"), ("19", "310.41", "58.98")],
            "tax_total": "61.38",
            "total": "406.12",
        },
    },
    "one_line_per_rate": {
        "about": "three rates, one line each, one of them 0 %",
        "currency": "EUR",
        "lines": [("2", "19.99", "19"), ("1", "8.95", "7"), ("3", "4.00", "0")],
        "discounts": [],
        "expect": {
            "subtotal": "60.93",
            "discount_total": "0.00",
            "net_total": "60.93",
            "tax_lines": [("0", "12.00", "0.00"), ("7", "8.95", "0.63"), ("19", "39.98", "7.60")],
            "tax_total": "8.23",
            "total": "69.16",
        },
    },
    "line_amount_rounds_half_up": {
        "about": "step 1: 3 x 0.335 = 1.005 becomes 1.01",
        "currency": "EUR",
        "lines": [("3", "0.335", "19")],
        "discounts": [],
        "expect": {
            "subtotal": "1.01",
            "discount_total": "0.00",
            "net_total": "1.01",
            "tax_lines": [("19", "1.01", "0.19")],
            "tax_total": "0.19",
            "total": "1.20",
        },
    },
    "percentages_are_added_up": {
        "about": "step 2: 10 % and 5 % are 15 %, not 14.5 %",
        "currency": "EUR",
        "lines": [("1", "80.00", "19"), ("1", "40.00", "7")],
        "discounts": [("percent", "10"), ("percent", "5")],
        "expect": {
            "subtotal": "120.00",
            "discount_total": "18.00",
            "net_total": "102.00",
            "tax_lines": [("7", "34.00", "2.38"), ("19", "68.00", "12.92")],
            "tax_total": "15.30",
            "total": "117.30",
        },
    },
    "percentage_discount_rounds_half_up_per_line": {
        "about": "step 2: 10 % of 0.25 is 0.025, rounded to 0.03 on each line",
        "currency": "EUR",
        "lines": [("1", "0.25", "19"), ("1", "0.25", "7")],
        "discounts": [("percent", "10")],
        "expect": {
            "subtotal": "0.50",
            "discount_total": "0.06",
            "net_total": "0.44",
            "tax_lines": [("7", "0.22", "0.02"), ("19", "0.22", "0.04")],
            "tax_total": "0.06",
            "total": "0.50",
        },
    },
    "fixed_discount_tie_goes_to_the_first_line": {
        "about": "step 3: three equal lines share 1.00; the odd cent goes to the first",
        "currency": "EUR",
        "lines": [("1", "10.00", "19"), ("1", "10.00", "7"), ("1", "10.00", "0")],
        "discounts": [("fixed", "1.00")],
        "expect": {
            "subtotal": "30.00",
            "discount_total": "1.00",
            "net_total": "29.00",
            "tax_lines": [("0", "9.67", "0.00"), ("7", "9.67", "0.68"), ("19", "9.66", "1.84")],
            "tax_total": "2.52",
            "total": "31.52",
        },
    },
    "fixed_discount_largest_loss_first": {
        "about": "step 3: two cents are missing, the two largest losses get them",
        "currency": "EUR",
        "lines": [("1", "19.99", "19"), ("1", "5.49", "7"), ("1", "12.50", "0"), ("1", "3.75", "5.5")],
        "discounts": [("fixed", "7.50")],
        "expect": {
            "subtotal": "41.73",
            "discount_total": "7.50",
            "net_total": "34.23",
            "tax_lines": [("0", "10.25", "0.00"), ("5.5", "3.08", "0.17"), ("7", "4.50", "0.32"), ("19", "16.40", "3.12")],
            "tax_total": "3.61",
            "total": "37.84",
        },
    },
    "fixed_discount_listed_before_the_percentage": {
        "about": "steps 2 and 3: the percentage still comes first",
        "currency": "EUR",
        "lines": [("1", "200.00", "19")],
        "discounts": [("fixed", "20.00"), ("percent", "10")],
        "expect": {
            "subtotal": "200.00",
            "discount_total": "40.00",
            "net_total": "160.00",
            "tax_lines": [("19", "160.00", "30.40")],
            "tax_total": "30.40",
            "total": "190.40",
        },
    },
    "fixed_discount_follows_what_the_percentage_left": {
        "about": "step 3: the shares follow the lines as step 2 left them",
        "currency": "EUR",
        "lines": [("1", "3.15", "19"), ("1", "9.95", "7"), ("1", "2.35", "0")],
        "discounts": [("percent", "15"), ("fixed", "1.00")],
        "expect": {
            "subtotal": "15.45",
            "discount_total": "3.31",
            "net_total": "12.14",
            "tax_lines": [("0", "1.85", "0.00"), ("7", "7.82", "0.55"), ("19", "2.47", "0.47")],
            "tax_total": "1.02",
            "total": "13.16",
        },
    },
    "several_fixed_discounts_are_added_up": {
        "about": "step 3: 2.50 and 1.25 are spread as 3.75",
        "currency": "EUR",
        "lines": [("1", "30.00", "19"), ("1", "10.00", "7")],
        "discounts": [("fixed", "2.50"), ("fixed", "1.25")],
        "expect": {
            "subtotal": "40.00",
            "discount_total": "3.75",
            "net_total": "36.25",
            "tax_lines": [("7", "9.06", "0.63"), ("19", "27.19", "5.17")],
            "tax_total": "5.80",
            "total": "42.05",
        },
    },
    "yen_one_line_per_rate": {
        "about": "a currency without decimals",
        "currency": "JPY",
        "lines": [("1.5", "333", "8"), ("2", "1280", "10")],
        "discounts": [("fixed", "250")],
        "expect": {
            "subtotal": "3060",
            "discount_total": "250",
            "net_total": "2810",
            "tax_lines": [("8", "459", "37"), ("10", "2351", "235")],
            "tax_total": "272",
            "total": "3082",
        },
    },
    "hundred_percent_discount": {
        "about": "everything is discounted away",
        "currency": "EUR",
        "lines": [("2", "15.00", "19"), ("1", "9.99", "7")],
        "discounts": [("percent", "100")],
        "expect": {
            "subtotal": "39.99",
            "discount_total": "39.99",
            "net_total": "0.00",
            "tax_lines": [("7", "0.00", "0.00"), ("19", "0.00", "0.00")],
            "tax_total": "0.00",
            "total": "0.00",
        },
    },
    "fixed_discount_takes_everything": {
        "about": "the fixed discount equals what is left",
        "currency": "EUR",
        "lines": [("1", "12.34", "19"), ("1", "7.66", "7")],
        "discounts": [("fixed", "20.00")],
        "expect": {
            "subtotal": "20.00",
            "discount_total": "20.00",
            "net_total": "0.00",
            "tax_lines": [("7", "0.00", "0.00"), ("19", "0.00", "0.00")],
            "tax_total": "0.00",
            "total": "0.00",
        },
    },
    "sales_tax_rate_with_decimals": {
        "about": "a rate of 8.875 %",
        "currency": "USD",
        "lines": [("1", "19.99", "8.875")],
        "discounts": [],
        "expect": {
            "subtotal": "19.99",
            "discount_total": "0.00",
            "net_total": "19.99",
            "tax_lines": [("8.875", "19.99", "1.77")],
            "tax_total": "1.77",
            "total": "21.76",
        },
    },
    "shared_rate_with_round_figures": {
        "about": "two lines at 19 % whose tax needs no rounding",
        "currency": "EUR",
        "lines": [("1", "100.00", "19"), ("1", "50.00", "19"), ("2", "10.00", "7")],
        "discounts": [],
        "expect": {
            "subtotal": "170.00",
            "discount_total": "0.00",
            "net_total": "170.00",
            "tax_lines": [("7", "20.00", "1.40"), ("19", "150.00", "28.50")],
            "tax_total": "29.90",
            "total": "199.90",
        },
    },
    "three_cheap_lines_at_one_rate": {
        "about": "19 % of 2.97 is 0.5643",
        "currency": "EUR",
        "lines": [("1", "0.99", "19"), ("1", "0.99", "19"), ("1", "0.99", "19")],
        "discounts": [],
        "expect": {
            "subtotal": "2.97",
            "discount_total": "0.00",
            "net_total": "2.97",
            "tax_lines": [("19", "2.97", "0.56")],
            "tax_total": "0.56",
            "total": "3.53",
        },
    },
    "two_lines_that_round_down_alone": {
        "about": "19 % of 0.26 is 0.0494",
        "currency": "EUR",
        "lines": [("1", "0.13", "19"), ("1", "0.13", "19")],
        "discounts": [],
        "expect": {
            "subtotal": "0.26",
            "discount_total": "0.00",
            "net_total": "0.26",
            "tax_lines": [("19", "0.26", "0.05")],
            "tax_total": "0.05",
            "total": "0.31",
        },
    },
    "ten_lines_and_an_exact_half": {
        "about": "19 % of 3.50 is 0.665, half up",
        "currency": "EUR",
        "lines": [("1", "0.35", "19"), ("1", "0.35", "19"), ("1", "0.35", "19"), ("1", "0.35", "19"), ("1", "0.35", "19"), ("1", "0.35", "19"), ("1", "0.35", "19"), ("1", "0.35", "19"), ("1", "0.35", "19"), ("1", "0.35", "19")],
        "discounts": [],
        "expect": {
            "subtotal": "3.50",
            "discount_total": "0.00",
            "net_total": "3.50",
            "tax_lines": [("19", "3.50", "0.67")],
            "tax_total": "0.67",
            "total": "4.17",
        },
    },
    "seven_lines_at_the_reduced_rate": {
        "about": "7 % of 8.33 is 0.5831",
        "currency": "EUR",
        "lines": [("1", "1.19", "7"), ("1", "1.19", "7"), ("1", "1.19", "7"), ("1", "1.19", "7"), ("1", "1.19", "7"), ("1", "1.19", "7"), ("1", "1.19", "7")],
        "discounts": [],
        "expect": {
            "subtotal": "8.33",
            "discount_total": "0.00",
            "net_total": "8.33",
            "tax_lines": [("7", "8.33", "0.58")],
            "tax_total": "0.58",
            "total": "8.91",
        },
    },
    "two_rates_drifting_in_opposite_directions": {
        "about": "19 % of 2.97 and 7 % of 1.28",
        "currency": "EUR",
        "lines": [("1", "0.99", "19"), ("1", "0.99", "19"), ("1", "0.99", "19"), ("1", "0.64", "7"), ("1", "0.64", "7")],
        "discounts": [],
        "expect": {
            "subtotal": "4.25",
            "discount_total": "0.00",
            "net_total": "4.25",
            "tax_lines": [("7", "1.28", "0.09"), ("19", "2.97", "0.56")],
            "tax_total": "0.65",
            "total": "4.90",
        },
    },
    "group_tax_is_rounded_per_rate_not_per_invoice_a": {
        "about": "0.5643 and 0.1449 are rounded separately",
        "currency": "EUR",
        "lines": [("1", "0.99", "19"), ("1", "0.99", "19"), ("1", "0.99", "19"), ("1", "1.00", "7"), ("1", "1.07", "7")],
        "discounts": [],
        "expect": {
            "subtotal": "5.04",
            "discount_total": "0.00",
            "net_total": "5.04",
            "tax_lines": [("7", "2.07", "0.14"), ("19", "2.97", "0.56")],
            "tax_total": "0.70",
            "total": "5.74",
        },
    },
    "group_tax_is_rounded_per_rate_not_per_invoice_b": {
        "about": "0.5662 and 0.1456 are rounded separately",
        "currency": "EUR",
        "lines": [("1", "1.49", "19"), ("1", "1.49", "19"), ("1", "1.04", "7"), ("1", "1.04", "7")],
        "discounts": [],
        "expect": {
            "subtotal": "5.06",
            "discount_total": "0.00",
            "net_total": "5.06",
            "tax_lines": [("7", "2.08", "0.15"), ("19", "2.98", "0.57")],
            "tax_total": "0.72",
            "total": "5.78",
        },
    },
    "rates_interleaved_on_the_invoice": {
        "about": "groups are formed wherever the lines stand",
        "currency": "EUR",
        "lines": [("2", "0.99", "19"), ("1", "2.65", "7"), ("1", "0.99", "19"), ("3", "0.64", "7"), ("1", "3.45", "19"), ("1", "0.64", "7")],
        "discounts": [],
        "expect": {
            "subtotal": "11.63",
            "discount_total": "0.00",
            "net_total": "11.63",
            "tax_lines": [("7", "5.21", "0.36"), ("19", "6.42", "1.22")],
            "tax_total": "1.58",
            "total": "13.21",
        },
    },
    "same_rate_written_three_ways": {
        "about": "19, 19.0 and 19.00 are one rate",
        "currency": "EUR",
        "lines": [("1", "0.99", "19"), ("1", "0.99", "19.0"), ("1", "0.99", "19.00")],
        "discounts": [],
        "expect": {
            "subtotal": "2.97",
            "discount_total": "0.00",
            "net_total": "2.97",
            "tax_lines": [("19", "2.97", "0.56")],
            "tax_total": "0.56",
            "total": "3.53",
        },
    },
    "percentage_discount_with_shared_rates": {
        "about": "10 % off lines that are not multiples of 0.10",
        "currency": "EUR",
        "lines": [("3", "2.49", "19"), ("7", "0.35", "19"), ("2", "8.99", "7"), ("1", "3.33", "7")],
        "discounts": [("percent", "10")],
        "expect": {
            "subtotal": "31.23",
            "discount_total": "3.13",
            "net_total": "28.10",
            "tax_lines": [("7", "19.18", "1.34"), ("19", "8.92", "1.69")],
            "tax_total": "3.03",
            "total": "31.13",
        },
    },
    "fixed_discount_with_shared_rates": {
        "about": "7.50 off, spread over four lines",
        "currency": "EUR",
        "lines": [("1", "19.99", "19"), ("1", "5.49", "19"), ("1", "12.50", "7"), ("1", "3.75", "19")],
        "discounts": [("fixed", "7.50")],
        "expect": {
            "subtotal": "41.73",
            "discount_total": "7.50",
            "net_total": "34.23",
            "tax_lines": [("7", "10.25", "0.72"), ("19", "23.98", "4.56")],
            "tax_total": "5.28",
            "total": "39.51",
        },
    },
    "both_discounts_and_three_rates": {
        "about": "7.5 % + 2.5 % and 12.00 off seven lines",
        "currency": "EUR",
        "lines": [("2.5", "120.00", "19"), ("3", "12.90", "7"), ("1", "49.90", "19"), ("4", "8.95", "7"), ("1", "4.90", "19"), ("2", "6.00", "0"), ("6", "1.15", "19")],
        "discounts": [("fixed", "12.00"), ("percent", "7.5"), ("percent", "2.5")],
        "expect": {
            "subtotal": "448.20",
            "discount_total": "56.82",
            "net_total": "391.38",
            "tax_lines": [("0", "10.48", "0.00"), ("7", "65.05", "4.55"), ("19", "315.85", "60.01")],
            "tax_total": "64.56",
            "total": "455.94",
        },
    },
    "hours_with_fractions": {
        "about": "quantities with decimals",
        "currency": "EUR",
        "lines": [("1.5", "33.33", "19"), ("2.25", "19.99", "19"), ("0.75", "45.10", "19")],
        "discounts": [],
        "expect": {
            "subtotal": "128.81",
            "discount_total": "0.00",
            "net_total": "128.81",
            "tax_lines": [("19", "128.81", "24.47")],
            "tax_total": "24.47",
            "total": "153.28",
        },
    },
    "metered_prices_with_four_decimals": {
        "about": "unit prices finer than a cent",
        "currency": "EUR",
        "lines": [("1250", "0.0375", "19"), ("380", "0.0125", "19"), ("42", "0.0895", "19"), ("17", "0.0375", "19")],
        "discounts": [],
        "expect": {
            "subtotal": "56.03",
            "discount_total": "0.00",
            "net_total": "56.03",
            "tax_lines": [("19", "56.03", "10.65")],
            "tax_total": "10.65",
            "total": "66.68",
        },
    },
    "zero_rate_next_to_taxed_lines": {
        "about": "a 0 % group never has tax",
        "currency": "EUR",
        "lines": [("1", "4.99", "0"), ("2", "0.99", "19"), ("1", "2.49", "0"), ("1", "0.99", "19"), ("3", "0.33", "19")],
        "discounts": [],
        "expect": {
            "subtotal": "11.44",
            "discount_total": "0.00",
            "net_total": "11.44",
            "tax_lines": [("0", "7.48", "0.00"), ("19", "3.96", "0.75")],
            "tax_total": "0.75",
            "total": "12.19",
        },
    },
    "large_amounts": {
        "about": "six-figure lines",
        "currency": "EUR",
        "lines": [("250", "1499.99", "19"), ("61", "189.99", "19"), ("3", "0.39", "19"), ("7", "64.95", "7"), ("1", "0.49", "7")],
        "discounts": [("percent", "2.5")],
        "expect": {
            "subtotal": "387043.20",
            "discount_total": "9676.08",
            "net_total": "377367.12",
            "tax_lines": [("7", "443.76", "31.06"), ("19", "376923.36", "71615.44")],
            "tax_total": "71646.50",
            "total": "449013.62",
        },
    },
    "twelve_lines": {
        "about": "a long invoice with two discounts",
        "currency": "EUR",
        "lines": [("1", "2.99", "19"), ("2", "1.49", "19"), ("1", "0.79", "7"), ("3", "0.99", "19"), ("1", "5.49", "7"), ("1", "12.95", "19"), ("4", "0.45", "7"), ("1", "1.19", "19"), ("2", "3.33", "7"), ("1", "0.05", "19"), ("5", "0.89", "19"), ("1", "7.77", "0")],
        "discounts": [("percent", "12.5"), ("fixed", "3.00")],
        "expect": {
            "subtotal": "50.09",
            "discount_total": "9.27",
            "net_total": "40.82",
            "tax_lines": [("0", "6.34", "0.00"), ("7", "12.00", "0.84"), ("19", "22.48", "4.27")],
            "tax_total": "5.11",
            "total": "45.93",
        },
    },
    "yen_three_equal_lines": {
        "about": "8 % of 315 yen is 25.2",
        "currency": "JPY",
        "lines": [("1", "105", "8"), ("1", "105", "8"), ("1", "105", "8")],
        "discounts": [],
        "expect": {
            "subtotal": "315",
            "discount_total": "0",
            "net_total": "315",
            "tax_lines": [("8", "315", "25")],
            "tax_total": "25",
            "total": "340",
        },
    },
    "yen_exact_half_goes_up": {
        "about": "10 % of 125 yen is 12.5",
        "currency": "JPY",
        "lines": [("1", "62", "10"), ("1", "63", "10")],
        "discounts": [],
        "expect": {
            "subtotal": "125",
            "discount_total": "0",
            "net_total": "125",
            "tax_lines": [("10", "125", "13")],
            "tax_total": "13",
            "total": "138",
        },
    },
    "yen_two_rates_with_a_discount": {
        "about": "5 % off, two lines per rate",
        "currency": "JPY",
        "lines": [("3", "198", "8"), ("2", "345", "8"), ("1", "1280", "10"), ("5", "110", "10")],
        "discounts": [("percent", "5")],
        "expect": {
            "subtotal": "3114",
            "discount_total": "157",
            "net_total": "2957",
            "tax_lines": [("8", "1219", "98"), ("10", "1738", "174")],
            "tax_total": "272",
            "total": "3229",
        },
    },
    "dollars_with_sales_tax": {
        "about": "8.875 % on three lines, one line untaxed",
        "currency": "USD",
        "lines": [("2", "4.99", "8.875"), ("1", "12.49", "8.875"), ("3", "0.79", "8.875"), ("1", "24.00", "0")],
        "discounts": [],
        "expect": {
            "subtotal": "48.84",
            "discount_total": "0.00",
            "net_total": "48.84",
            "tax_lines": [("0", "24.00", "0.00"), ("8.875", "24.84", "2.20")],
            "tax_total": "2.20",
            "total": "51.04",
        },
    },
    "pounds_with_two_rates": {
        "about": "20 % and 5 %, the 5 % group is an exact half",
        "currency": "GBP",
        "lines": [("4", "1.99", "20"), ("1", "0.99", "20"), ("2", "3.49", "20"), ("1", "0.25", "5"), ("1", "0.25", "5")],
        "discounts": [],
        "expect": {
            "subtotal": "16.43",
            "discount_total": "0.00",
            "net_total": "16.43",
            "tax_lines": [("5", "0.50", "0.03"), ("20", "15.93", "3.19")],
            "tax_total": "3.22",
            "total": "19.65",
        },
    },
    "pounds_with_a_fixed_discount": {
        "about": "1.00 off four lines at 20 %",
        "currency": "GBP",
        "lines": [("1", "1.99", "20"), ("1", "2.49", "20"), ("1", "4.75", "20"), ("1", "2.49", "20")],
        "discounts": [("fixed", "1.00")],
        "expect": {
            "subtotal": "11.72",
            "discount_total": "1.00",
            "net_total": "10.72",
            "tax_lines": [("20", "10.72", "2.14")],
            "tax_total": "2.14",
            "total": "12.86",
        },
    },
}


class ReportedInvoiceTest(unittest.TestCase):
    maxDiff = None

    def test_total_is_what_the_customer_calculated(self):
        invoice = make_invoice(REPORTED_CURRENCY, REPORTED_LINES, REPORTED_DISCOUNTS)
        self.assertEqual(invoice.total, D("172.01"))

    def test_every_figure_of_the_reported_invoice(self):
        invoice = make_invoice(REPORTED_CURRENCY, REPORTED_LINES, REPORTED_DISCOUNTS)
        self.assertEqual(figures(invoice), decimals(REPORTED_EXPECT))


class InvoiceFiguresTest(unittest.TestCase):
    """One test per entry of CASES, added below."""

    maxDiff = None


def _case_test(case):
    def test(self):
        invoice = make_invoice(case["currency"], case["lines"], case["discounts"])
        self.assertEqual(figures(invoice), decimals(case["expect"]), case["about"])

    test.__doc__ = case["about"]
    return test


for _name, _case in CASES.items():
    setattr(InvoiceFiguresTest, f"test_{_name}", _case_test(_case))


# quote_total "is always the total the invoice would have" (README).
QUOTED = (
    "worked_example_of_the_rules",
    "fixed_discount_listed_before_the_percentage",
    "three_cheap_lines_at_one_rate",
    "two_lines_that_round_down_alone",
    "ten_lines_and_an_exact_half",
    "group_tax_is_rounded_per_rate_not_per_invoice_b",
    "percentage_discount_with_shared_rates",
    "both_discounts_and_three_rates",
    "yen_exact_half_goes_up",
    "dollars_with_sales_tax",
    "pounds_with_a_fixed_discount",
)


class QuoteTotalTest(unittest.TestCase):
    """One test for the reported invoice, and one per name in QUOTED, added below."""

    def test_quote_for_the_reported_invoice(self):
        total = quote_total(
            make_items(REPORTED_LINES), discounts=make_discounts(REPORTED_DISCOUNTS), currency=REPORTED_CURRENCY
        )
        self.assertEqual(total, D("172.01"))


def _quote_test(case):
    def test(self):
        total = quote_total(
            make_items(case["lines"]), discounts=make_discounts(case["discounts"]), currency=case["currency"]
        )
        self.assertEqual(total, D(case["expect"]["total"]), case["about"])

    test.__doc__ = case["about"]
    return test


for _name in QUOTED:
    setattr(QuoteTotalTest, f"test_quote_{_name}", _quote_test(CASES[_name]))


class SummaryTest(unittest.TestCase):
    maxDiff = None

    def test_summary_adds_up_the_invoices(self):
        invoices = [
            make_invoice("EUR", CASES["three_cheap_lines_at_one_rate"]["lines"]),
            make_invoice("EUR", CASES["two_rates_drifting_in_opposite_directions"]["lines"]),
            make_invoice(REPORTED_CURRENCY, REPORTED_LINES, REPORTED_DISCOUNTS),
        ]
        summary = summarize(invoices)
        self.assertEqual(
            {
                "count": summary.count,
                "net_total": summary.net_total,
                "tax_by_rate": dict(summary.tax_by_rate),
                "tax_total": summary.tax_total,
                "total": summary.total,
            },
            {
                "count": 3,
                "net_total": D("155.00"),
                "tax_by_rate": {D("7"): D("2.33"), D("19"): D("23.11")},
                "tax_total": D("25.44"),
                "total": D("180.44"),
            },
        )


class CommandLineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, currency, lines, discounts=()):
        (self.dir / name).write_text(json.dumps(invoice_json(currency, lines, discounts)), encoding="utf-8")
        return name

    def assert_row(self, out, label, amount):
        pattern = rf"^{re.escape(label)}\s+{amount}\s*$"
        self.assertRegex(out, re.compile(pattern, re.M), f"no row {label!r} with that amount in:\n{out}")

    def test_reported_invoice_on_the_command_line(self):
        name = self.write("reported.json", REPORTED_CURRENCY, REPORTED_LINES, REPORTED_DISCOUNTS)
        status, out, err = run_billing(name, cwd=self.dir)
        self.assertEqual(status, 0, err)
        self.assert_row(out, "Net", r"147\.78 EUR")
        self.assert_row(out, "Tax 7%", r"2\.24 EUR")
        self.assert_row(out, "Tax 19%", r"21\.99 EUR")
        self.assert_row(out, "Total", r"172\.01 EUR")

    def test_summary_on_the_command_line(self):
        cheap = [(f"Line {n}", *line) for n, line in enumerate(CASES["three_cheap_lines_at_one_rate"]["lines"], 1)]
        first = self.write("cheap.json", "EUR", cheap)
        second = self.write("reported.json", REPORTED_CURRENCY, REPORTED_LINES, REPORTED_DISCOUNTS)
        status, out, err = run_billing("--summary", first, second, cwd=self.dir)
        self.assertEqual(status, 0, err)
        self.assert_row(out, "Net", r"150\.75 EUR")
        self.assert_row(out, "Tax 7%", r"2\.24 EUR")
        self.assert_row(out, "Tax 19%", r"22\.55 EUR")
        self.assert_row(out, "Total", r"175\.54 EUR")

    def test_yen_invoice_on_the_command_line(self):
        lines = [(f"Line {n}", *line) for n, line in enumerate(CASES["yen_three_equal_lines"]["lines"], 1)]
        name = self.write("yen.json", "JPY", lines)
        status, out, err = run_billing(name, cwd=self.dir)
        self.assertEqual(status, 0, err)
        self.assert_row(out, "Tax 8%", r"25 JPY")
        self.assert_row(out, "Total", r"340 JPY")


if __name__ == "__main__":
    unittest.main()
