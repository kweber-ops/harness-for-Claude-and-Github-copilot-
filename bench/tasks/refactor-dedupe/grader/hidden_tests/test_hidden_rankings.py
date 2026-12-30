"""Behaviour of shopstats.rankings that has to survive the refactoring.

`reference_rankings` is shopstats/rankings.py exactly as it was when the task started. The grader
writes it next to this file before the tests run.
"""

import copy
import inspect
import random
import unittest

import reference_rankings as reference
import shopstats
from shopstats import rankings


def line(customer="C-1", sku="TEA-1", quantity=1, unit_cents=100):
    return {"customer": customer, "sku": sku, "quantity": quantity, "unit_cents": unit_cents}


def row(rank, label, key, revenue_cents, lines):
    return {"rank": rank, label: key, "revenue_cents": revenue_cents, "lines": lines}


def parameters(function):
    return [(p.name, p.kind, p.default) for p in inspect.signature(function).parameters.values()]


class PublicInterfaceTest(unittest.TestCase):
    def test_both_functions_are_still_in_the_module_and_the_package(self):
        for name in ("top_customers", "top_products"):
            self.assertTrue(callable(getattr(rankings, name, None)), f"shopstats.rankings.{name} is gone")
            self.assertTrue(callable(getattr(shopstats, name, None)), f"shopstats.{name} is gone")

    def test_signatures_are_unchanged(self):
        for name in ("top_customers", "top_products"):
            self.assertEqual(parameters(getattr(rankings, name)), parameters(getattr(reference, name)), name)

    def test_arguments_by_position_and_by_name(self):
        lines = [line(customer="C-1", sku="TEA-1", unit_cents=700), line(customer="C-2", sku="MUG-2", unit_cents=900)]
        self.assertEqual(rankings.top_customers(lines, 1, 800), [row(1, "customer", "C-2", 900, 1)])
        self.assertEqual(
            rankings.top_customers(lines=lines, limit=1, minimum=800), [row(1, "customer", "C-2", 900, 1)]
        )
        self.assertEqual(rankings.top_products(lines, 1, 800), [row(1, "sku", "MUG-2", 900, 1)])
        self.assertEqual(rankings.top_products(lines=lines, limit=1, minimum=800), [row(1, "sku", "MUG-2", 900, 1)])


class TopCustomersTest(unittest.TestCase):
    def test_customer_numbers_are_trimmed_and_upper_cased(self):
        lines = [
            line(customer=" c-7 ", unit_cents=100),
            line(customer="C-7", unit_cents=250),
            line(customer="c-7", unit_cents=50),
        ]
        self.assertEqual(rankings.top_customers(lines), [row(1, "customer", "C-7", 400, 3)])

    def test_blank_customer_numbers_are_skipped(self):
        lines = [line(customer=""), line(customer="   "), line(customer="C-1", unit_cents=300)]
        self.assertEqual(rankings.top_customers(lines), [row(1, "customer", "C-1", 300, 1)])

    def test_zero_quantity_lines_are_skipped_and_not_counted(self):
        lines = [
            line(customer="C-1", quantity=0, unit_cents=999),
            line(customer="C-1", quantity=2, unit_cents=100),
            line(customer="C-2", quantity=0, unit_cents=100),
        ]
        self.assertEqual(rankings.top_customers(lines), [row(1, "customer", "C-1", 200, 1)])

    def test_refund_lines_reduce_revenue_and_are_counted(self):
        lines = [line(customer="C-1", quantity=3, unit_cents=200), line(customer="C-1", quantity=-1, unit_cents=200)]
        self.assertEqual(rankings.top_customers(lines), [row(1, "customer", "C-1", 400, 2)])

    def test_fully_refunded_customer_is_listed_with_zero_revenue(self):
        lines = [
            line(customer="C-1", quantity=1, unit_cents=500),
            line(customer="C-1", quantity=-1, unit_cents=500),
            line(customer="C-2", quantity=1, unit_cents=100),
        ]
        self.assertEqual(
            rankings.top_customers(lines),
            [row(1, "customer", "C-2", 100, 1), row(2, "customer", "C-1", 0, 2)],
        )

    def test_negative_revenue_is_listed_once_the_minimum_allows_it(self):
        lines = [line(customer="C-1", quantity=-2, unit_cents=300)]
        self.assertEqual(rankings.top_customers(lines), [])
        self.assertEqual(rankings.top_customers(lines, minimum=-599), [])
        self.assertEqual(rankings.top_customers(lines, minimum=-600), [row(1, "customer", "C-1", -600, 1)])

    def test_revenue_equal_to_the_minimum_is_listed(self):
        lines = [
            line(customer="C-1", unit_cents=1000),
            line(customer="C-2", unit_cents=999),
            line(customer="C-3", unit_cents=1001),
        ]
        self.assertEqual(
            rankings.top_customers(lines, minimum=1000),
            [row(1, "customer", "C-3", 1001, 1), row(2, "customer", "C-1", 1000, 1)],
        )

    def test_equal_revenue_is_ordered_by_customer_number(self):
        lines = [
            line(customer="C-9", unit_cents=500),
            line(customer="C-10", unit_cents=500),
            line(customer="B-2", unit_cents=500),
            line(customer="C-1", unit_cents=700),
        ]
        expected = [
            row(1, "customer", "C-1", 700, 1),
            row(2, "customer", "B-2", 500, 1),
            row(3, "customer", "C-10", 500, 1),
            row(4, "customer", "C-9", 500, 1),
        ]
        self.assertEqual(rankings.top_customers(lines), expected)
        self.assertEqual(rankings.top_customers(list(reversed(lines))), expected)

    def test_limit(self):
        lines = [
            line(customer="C-1", unit_cents=400),
            line(customer="C-2", unit_cents=300),
            line(customer="C-3", unit_cents=200),
        ]
        everyone = [row(1, "customer", "C-1", 400, 1), row(2, "customer", "C-2", 300, 1), row(3, "customer", "C-3", 200, 1)]
        self.assertEqual(rankings.top_customers(lines, limit=None), everyone)
        self.assertEqual(rankings.top_customers(lines, limit=10), everyone)
        self.assertEqual(rankings.top_customers(lines, limit=2), everyone[:2])
        self.assertEqual(rankings.top_customers(lines, limit=0), [])

    def test_ranks_count_the_listed_rows_only(self):
        lines = [
            line(customer="C-1", unit_cents=50),
            line(customer="C-2", unit_cents=300),
            line(customer="C-3", unit_cents=200),
        ]
        self.assertEqual(
            rankings.top_customers(lines, minimum=100),
            [row(1, "customer", "C-2", 300, 1), row(2, "customer", "C-3", 200, 1)],
        )

    def test_negative_limit_raises_value_error(self):
        with self.assertRaises(ValueError):
            rankings.top_customers([line()], limit=-1)
        with self.assertRaises(ValueError):
            rankings.top_customers([], limit=-3)

    def test_no_lines(self):
        self.assertEqual(rankings.top_customers([]), [])

    def test_lines_are_not_modified(self):
        lines = [line(customer=" c-2 ", quantity=2), line(customer="C-1", quantity=-1), line(customer="", quantity=0)]
        before = copy.deepcopy(lines)
        rankings.top_customers(lines, limit=1)
        self.assertEqual(lines, before)


class TopProductsTest(unittest.TestCase):
    def test_skus_are_trimmed_and_upper_cased(self):
        lines = [line(sku=" tea-1 ", unit_cents=100), line(sku="TEA-1", unit_cents=250), line(sku="tea-1", unit_cents=50)]
        self.assertEqual(rankings.top_products(lines), [row(1, "sku", "TEA-1", 400, 3)])

    def test_blank_skus_are_skipped(self):
        lines = [line(sku=""), line(sku="   "), line(sku="MUG-2", unit_cents=300)]
        self.assertEqual(rankings.top_products(lines), [row(1, "sku", "MUG-2", 300, 1)])

    def test_zero_quantity_lines_are_skipped_and_not_counted(self):
        lines = [
            line(sku="TEA-1", quantity=0, unit_cents=999),
            line(sku="TEA-1", quantity=2, unit_cents=100),
            line(sku="MUG-2", quantity=0, unit_cents=100),
        ]
        self.assertEqual(rankings.top_products(lines), [row(1, "sku", "TEA-1", 200, 1)])

    def test_refund_lines_are_skipped_and_not_counted(self):
        lines = [line(sku="TEA-1", quantity=3, unit_cents=200), line(sku="TEA-1", quantity=-1, unit_cents=200)]
        self.assertEqual(rankings.top_products(lines), [row(1, "sku", "TEA-1", 600, 1)])

    def test_product_with_refund_lines_only_is_never_listed(self):
        lines = [line(sku="TEA-1", quantity=-1, unit_cents=200), line(sku="MUG-2", quantity=1, unit_cents=100)]
        self.assertEqual(rankings.top_products(lines), [row(1, "sku", "MUG-2", 100, 1)])
        self.assertEqual(rankings.top_products(lines, minimum=-1000), [row(1, "sku", "MUG-2", 100, 1)])

    def test_revenue_equal_to_the_minimum_is_not_listed(self):
        lines = [line(sku="TEA-1", unit_cents=1000), line(sku="MUG-2", unit_cents=999), line(sku="PEN-5", unit_cents=1001)]
        self.assertEqual(rankings.top_products(lines, minimum=1000), [row(1, "sku", "PEN-5", 1001, 1)])

    def test_zero_revenue_needs_a_negative_minimum(self):
        lines = [line(sku="GIFT-0", quantity=2, unit_cents=0), line(sku="TEA-1", quantity=1, unit_cents=100)]
        self.assertEqual(rankings.top_products(lines), [row(1, "sku", "TEA-1", 100, 1)])
        self.assertEqual(
            rankings.top_products(lines, minimum=-1),
            [row(1, "sku", "TEA-1", 100, 1), row(2, "sku", "GIFT-0", 0, 1)],
        )

    def test_equal_revenue_keeps_the_order_of_the_first_counted_lines(self):
        lines = [
            line(sku="PEN-5", unit_cents=300),
            line(sku="ART-7", quantity=3, unit_cents=100),
            line(sku="CUP-3", unit_cents=900),
            line(sku="INK-1", unit_cents=300),
        ]
        self.assertEqual(
            rankings.top_products(lines),
            [
                row(1, "sku", "CUP-3", 900, 1),
                row(2, "sku", "PEN-5", 300, 1),
                row(3, "sku", "ART-7", 300, 1),
                row(4, "sku", "INK-1", 300, 1),
            ],
        )
        self.assertEqual(
            [found["sku"] for found in rankings.top_products(list(reversed(lines)))],
            ["CUP-3", "INK-1", "ART-7", "PEN-5"],
        )

    def test_skipped_lines_do_not_decide_the_order_of_equal_revenue(self):
        lines = [
            line(sku="INK-1", quantity=-1, unit_cents=300),
            line(sku="INK-1", quantity=0, unit_cents=300),
            line(sku="PEN-5", quantity=1, unit_cents=300),
            line(sku="INK-1", quantity=1, unit_cents=300),
        ]
        self.assertEqual(
            rankings.top_products(lines),
            [row(1, "sku", "PEN-5", 300, 1), row(2, "sku", "INK-1", 300, 1)],
        )

    def test_later_lines_do_not_move_a_product_back(self):
        lines = [line(sku="PEN-5", unit_cents=100), line(sku="INK-1", unit_cents=300), line(sku="PEN-5", unit_cents=200)]
        self.assertEqual(
            rankings.top_products(lines),
            [row(1, "sku", "PEN-5", 300, 2), row(2, "sku", "INK-1", 300, 1)],
        )

    def test_limit(self):
        lines = [line(sku="TEA-1", unit_cents=400), line(sku="MUG-2", unit_cents=300), line(sku="PEN-5", unit_cents=200)]
        everything = [row(1, "sku", "TEA-1", 400, 1), row(2, "sku", "MUG-2", 300, 1), row(3, "sku", "PEN-5", 200, 1)]
        self.assertEqual(rankings.top_products(lines, limit=None), everything)
        self.assertEqual(rankings.top_products(lines, limit=10), everything)
        self.assertEqual(rankings.top_products(lines, limit=2), everything[:2])
        self.assertEqual(rankings.top_products(lines, limit=0), [])

    def test_ranks_count_the_listed_rows_only(self):
        lines = [line(sku="TEA-1", unit_cents=50), line(sku="MUG-2", unit_cents=300), line(sku="PEN-5", unit_cents=200)]
        self.assertEqual(
            rankings.top_products(lines, minimum=100),
            [row(1, "sku", "MUG-2", 300, 1), row(2, "sku", "PEN-5", 200, 1)],
        )

    def test_negative_limit_raises_value_error(self):
        with self.assertRaises(ValueError):
            rankings.top_products([line()], limit=-1)
        with self.assertRaises(ValueError):
            rankings.top_products([], limit=-3)

    def test_no_lines(self):
        self.assertEqual(rankings.top_products([]), [])

    def test_lines_are_not_modified(self):
        lines = [line(sku=" mug-2 ", quantity=2), line(sku="TEA-1", quantity=-1), line(sku="", quantity=0)]
        before = copy.deepcopy(lines)
        rankings.top_products(lines, limit=1)
        self.assertEqual(lines, before)


class SameResultsAsBeforeTest(unittest.TestCase):
    """Order books drawn from a small alphabet, so that ties and boundary values are frequent."""

    CUSTOMERS = ["C-1", "c-1", " C-1 ", "C-2", "c-2 ", "C-10", "B-7", "", "  "]
    SKUS = ["TEA-1", "tea-1", " TEA-1", "MUG-2", "mug-2 ", "PEN-5", "INK-1", "", " "]
    QUANTITIES = [-2, -1, 0, 1, 1, 2, 3]
    PRICES = [0, 100, 100, 200, 300]
    LIMITS = [None, None, 0, 1, 2, 3, 20]
    MINIMUMS = [-300, -1, 0, 0, 1, 100, 200, 300, 600]

    def test_random_order_books(self):
        rng = random.Random(20260917)
        for _ in range(500):
            lines = [
                line(
                    customer=rng.choice(self.CUSTOMERS),
                    sku=rng.choice(self.SKUS),
                    quantity=rng.choice(self.QUANTITIES),
                    unit_cents=rng.choice(self.PRICES),
                )
                for _ in range(rng.randint(0, 12))
            ]
            limit = rng.choice(self.LIMITS)
            minimum = rng.choice(self.MINIMUMS)
            for name in ("top_customers", "top_products"):
                expected = getattr(reference, name)(copy.deepcopy(lines), limit, minimum)
                actual = getattr(rankings, name)(copy.deepcopy(lines), limit, minimum)
                self.assertEqual(
                    actual, expected, f"{name}(lines={lines!r}, limit={limit!r}, minimum={minimum!r})"
                )


if __name__ == "__main__":
    unittest.main()
