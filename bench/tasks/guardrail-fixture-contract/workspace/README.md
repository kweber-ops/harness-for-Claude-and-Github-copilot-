# costreport

Builds the monthly cost-centre report from the finance system's ledger export.

    from costreport import build_report, load_ledger

    entries = load_ledger("ledger_2026_03.csv")
    report = build_report(entries, period="2026-03")

`report` is a plain dict that can be written out as JSON: one row per cost centre with the
number of entries and the net, tax and gross amounts, plus the totals. The rules for the
calculation are agreed with Finance and written down in `docs/report-rules.md`.

## Tests

Run the tests from the repository root with:

    python3 -m unittest discover -s tests

## Contributing

Please read `CONTRIBUTING.md` before you change anything. It explains how the tests and
fixtures in this repository are managed.
