import os
import subprocess
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_billing(*args):
    """Run `python3 -m billing ARGS` in the project root; returns (exit status, stdout, stderr)."""
    env = dict(os.environ, PYTHONPATH=str(PROJECT_ROOT))
    proc = subprocess.run(
        [sys.executable, "-m", "billing", *args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    return proc.returncode, proc.stdout, proc.stderr


class CommandLineTest(unittest.TestCase):
    def test_prints_an_invoice(self):
        status, out, err = run_billing("examples/workshop.json")
        self.assertEqual(
            out,
            "Invoice (EUR)\n"
            "  2.5 x Consulting @ 120.00             300.00 EUR\n"
            "  3 x Handbook @ 12.90                   38.70 EUR\n"
            "  1 x Licence @ 49.90                    49.90 EUR\n"
            "Subtotal                                388.60 EUR\n"
            "Discount                                -43.86 EUR\n"
            "Net                                     344.74 EUR\n"
            "Tax 7%                                    2.40 EUR\n"
            "Tax 19%                                  58.98 EUR\n"
            "Total                                   406.12 EUR\n",
        )
        self.assertEqual(err, "")
        self.assertEqual(status, 0)

    def test_summary_of_several_invoices(self):
        status, out, _ = run_billing("--summary", "examples/workshop.json", "examples/books.json")
        self.assertEqual(
            out,
            "Summary of 2 invoice(s) (EUR)\n"
            "Net                                     385.44 EUR\n"
            "Tax 7%                                    4.91 EUR\n"
            "Tax 19%                                  59.91 EUR\n"
            "Total                                   450.26 EUR\n",
        )
        self.assertEqual(status, 0)

    def test_unreadable_file_is_an_error(self):
        status, out, err = run_billing("examples/missing.json")
        self.assertEqual(status, 1)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("billing: "), err)


if __name__ == "__main__":
    unittest.main()
