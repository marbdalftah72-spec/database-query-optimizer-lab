import unittest

from query_optimizer_lab.catalog import Catalog, demo_catalog
from query_optimizer_lab.config import OptimizerConfig
from query_optimizer_lab.errors import CatalogError, ValidationError
from query_optimizer_lab.models import Column, Index, Predicate
from query_optimizer_lab.parser import parse_query
from query_optimizer_lab.stats import (
    Histogram, analyze_rows, column_selectivity, combined_selectivity, estimate_rows,
)
from query_optimizer_lab.validator import validate_catalog, validate_query


class TestCatalog(unittest.TestCase):
    def setUp(self):
        self.catalog = demo_catalog()

    def test_demo_schema(self):
        self.assertEqual(
            self.catalog.table_names(),
            ["customers", "order_items", "orders", "payments", "products"],
        )
        self.assertGreater(self.catalog.total_rows(), 1000000)

    def test_duplicate_table_rejected(self):
        with self.assertRaises(CatalogError):
            self.catalog.create_table("orders", ["id"])

    def test_unknown_table(self):
        with self.assertRaises(CatalogError):
            self.catalog.get_table("nope")

    def test_add_index_validates_column(self):
        with self.assertRaises(CatalogError):
            self.catalog.add_index(Index("bad", "orders", ("nope",)))

    def test_add_index_ok(self):
        self.catalog.add_index(Index("idx_o_cust", "orders", ("customer_id",)))
        self.assertIsNotNone(self.catalog.get_table("orders").index_on("customer_id"))

    def test_find_column_owner_qualified(self):
        self.assertEqual(self.catalog.find_column_owner("orders.total"), "orders")
        self.assertIsNone(self.catalog.find_column_owner("orders.nope"))

    def test_catalog_round_trip(self):
        clone = Catalog.from_dict(self.catalog.to_dict())
        self.assertEqual(clone.summary(), self.catalog.summary())

    def test_summary(self):
        summary = self.catalog.summary()
        self.assertEqual(summary["tables"], 5)
        self.assertEqual(summary["indexes"], 6)


class TestStats(unittest.TestCase):
    def setUp(self):
        self.catalog = demo_catalog()

    def test_equality_selectivity_uses_distinct(self):
        col = self.catalog.get_table("orders").column("status")  # 6 distinct
        sel = column_selectivity(col, Predicate("status", "=", "paid"))
        self.assertAlmostEqual(sel, 1 / 6, places=4)

    def test_range_selectivity_uses_min_max(self):
        col = self.catalog.get_table("products").column("price")  # 1..5000
        sel = column_selectivity(col, Predicate("price", "<", 2500))
        self.assertAlmostEqual(sel, 0.5, delta=0.01)

    def test_in_selectivity(self):
        col = Column("status", distinct_count=10)
        sel = column_selectivity(col, Predicate("status", "IN", ["a", "b"]))
        self.assertAlmostEqual(sel, 0.2)

    def test_is_null_selectivity(self):
        col = Column("paid_at", null_fraction=0.05)
        self.assertAlmostEqual(
            column_selectivity(col, Predicate("paid_at", "IS NULL")), 0.05
        )

    def test_combined_selectivity_multiplies(self):
        q = parse_query(
            "SELECT id FROM orders WHERE status = 'paid' AND customer_id = 7"
        )
        sel = combined_selectivity(self.catalog, q, "orders")
        self.assertLess(sel, 1 / 6)
        self.assertGreater(sel, 0)

    def test_estimate_rows(self):
        q = parse_query("SELECT id FROM customers WHERE id = 7")
        self.assertAlmostEqual(estimate_rows(self.catalog, q, "customers"), 1.0)

    def test_histogram(self):
        hist = Histogram.from_values(list(range(100)), bucket_count=10)
        self.assertEqual(hist.total, 100)
        self.assertAlmostEqual(hist.selectivity_below(50), 0.5, delta=0.06)

    def test_analyze_rows(self):
        rows = [{"status": "paid"}, {"status": "paid"}, {"status": None}]
        info = analyze_rows(rows, "status")
        self.assertEqual(info["distinct"], 1)
        self.assertEqual(info["nulls"], 1)


class TestValidatorAndConfig(unittest.TestCase):
    def setUp(self):
        self.catalog = demo_catalog()

    def test_valid_query(self):
        report = validate_query(
            self.catalog, parse_query("SELECT id FROM orders WHERE status = 'paid'")
        )
        self.assertTrue(report.valid)

    def test_unknown_table_and_column(self):
        report = validate_query(self.catalog, parse_query("SELECT nope FROM orders"))
        self.assertFalse(report.valid)
        report2 = validate_query(self.catalog, parse_query("SELECT id FROM ghosts"))
        self.assertFalse(report2.valid)

    def test_select_star_warning(self):
        report = validate_query(self.catalog, parse_query("SELECT * FROM products"))
        self.assertTrue(any("SELECT *" in w for w in report.warnings))

    def test_limit_without_order_warning(self):
        report = validate_query(
            self.catalog, parse_query("SELECT id FROM orders LIMIT 5")
        )
        self.assertTrue(any("LIMIT without ORDER BY" in w for w in report.warnings))

    def test_validate_catalog_ok(self):
        self.assertTrue(validate_catalog(self.catalog).valid)

    def test_config_validation(self):
        with self.assertRaises(ValidationError):
            OptimizerConfig(work_mem_kb=0).validate()
        with self.assertRaises(ValidationError):
            OptimizerConfig.from_dict({"unknown_key": 1})
        self.assertTrue(OptimizerConfig().validate())


if __name__ == "__main__":
    unittest.main()
