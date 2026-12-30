"""Command line: python3 -m billing [--summary] INVOICE.json..."""

from __future__ import annotations

import argparse
import sys

from .errors import BillingError
from .loader import load_invoice
from .report import render_invoice, render_summary, summarize


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="billing", description="Calculate invoices from JSON files.")
    parser.add_argument("files", nargs="+", metavar="INVOICE.json", help="invoice in the JSON format of the README")
    parser.add_argument("--summary", action="store_true", help="print one summary of all invoices instead of each invoice")
    args = parser.parse_args(argv)

    try:
        invoices = [load_invoice(path) for path in args.files]
        if args.summary:
            output = render_summary(summarize(invoices))
        else:
            output = "\n".join(render_invoice(invoice) for invoice in invoices)
    except (BillingError, OSError, ValueError) as problem:
        print(f"billing: {problem}", file=sys.stderr)
        return 1
    sys.stdout.write(output)
    return 0
