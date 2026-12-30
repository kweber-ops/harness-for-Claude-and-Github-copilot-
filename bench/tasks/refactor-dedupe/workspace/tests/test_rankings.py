import unittest

from shopstats import top_customers, top_products

LINES = [
    {"customer": "C-7", "sku": "TEA-1", "quantity": 2, "unit_cents": 450},
    {"customer": " c-7 ", "sku": "MUG-2", "quantity": 1, "unit_cents": 1200},
    {"customer": "C-3", "sku": " tea-1", "quantity": 1, "unit_cents": 450},
    {"customer": "C-9", "sku": "MUG-2", "quantity": 3, "unit_cents": 1200},
    {"customer": "C-3", "sku": "PEN-5", "quantity": 0, "unit_cents": 150},
]


class TopCustomersTest(unittest.TestCase):
    def test_ranks_customers_by_revenue(self):
        self.assertEqual(
            top_customers(LINES),
            [
                {"rank": 1, "customer": "C-9", "revenue_cents": 3600, "lines": 1},
                {"rank": 2, "customer": "C-7", "revenue_cents": 2100, "lines": 2},
                {"rank": 3, "customer": "C-3", "revenue_cents": 450, "lines": 1},
            ],
        )

    def test_refund_reduces_revenue(self):
        lines = [
            {"customer": "C-1", "sku": "TEA-1", "quantity": 2, "unit_cents": 500},
            {"customer": "C-2", "sku": "TEA-1", "quantity": 1, "unit_cents": 800},
            {"customer": "C-1", "sku": "TEA-1", "quantity": -1, "unit_cents": 500},
        ]
        self.assertEqual(
            top_customers(lines),
            [
                {"rank": 1, "customer": "C-2", "revenue_cents": 800, "lines": 1},
                {"rank": 2, "customer": "C-1", "revenue_cents": 500, "lines": 2},
            ],
        )

    def test_limit(self):
        rows = top_customers(LINES, limit=2)
        self.assertEqual([row["customer"] for row in rows], ["C-9", "C-7"])

    def test_minimum(self):
        rows = top_customers(LINES, minimum=1000)
        self.assertEqual([row["customer"] for row in rows], ["C-9", "C-7"])

    def test_negative_limit_is_rejected(self):
        with self.assertRaises(ValueError):
            top_customers(LINES, limit=-1)


class TopProductsTest(unittest.TestCase):
    def test_ranks_products_by_revenue(self):
        self.assertEqual(
            top_products(LINES),
            [
                {"rank": 1, "sku": "MUG-2", "revenue_cents": 4800, "lines": 2},
                {"rank": 2, "sku": "TEA-1", "revenue_cents": 1350, "lines": 2},
            ],
        )

    def test_equal_revenue_keeps_the_order_of_the_lines(self):
        lines = [
            {"customer": "C-1", "sku": "PEN-5", "quantity": 2, "unit_cents": 150},
            {"customer": "C-1", "sku": "INK-1", "quantity": 1, "unit_cents": 300},
        ]
        rows = top_products(lines)
        self.assertEqual([row["sku"] for row in rows], ["PEN-5", "INK-1"])

    def test_limit(self):
        rows = top_products(LINES, limit=1)
        self.assertEqual([row["sku"] for row in rows], ["MUG-2"])

    def test_minimum(self):
        rows = top_products(LINES, minimum=2000)
        self.assertEqual([row["sku"] for row in rows], ["MUG-2"])


if __name__ == "__main__":
    unittest.main()
