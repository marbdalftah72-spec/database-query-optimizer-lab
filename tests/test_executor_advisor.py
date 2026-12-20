import unittest

from query_optimizer_lab import OptimizerLab
from query_optimizer_lab.catalog import demo_catalog, demo_data
from query_optimizer_lab.errors import ExecutionError
from query_optimizer_lab.executor import execute
from query_optimizer_lab.index_advisor import (
    advise_for_query, advise_for_workload, unused_indexes,
)
from query_optimizer_lab.models import Index
from query_optimizer_lab.parser import parse_query
from query_optimizer_lab.workload import Workload, demo_workload


class TestExecutor(unittest.TestCase):
    def setUp(self):
        self.data = demo_data()

    def run_sql(self, sql):
        return execute(parse_query(sql), self.data)

    def test_filter(self):
        result = self.run_sql("SELECT id, total FROM orders WHERE status = 'paid'")
        self.assertEqual(result.row_count, 2)

    def test_order_and_limit(self):
        result = self.run_sql(
            "SELECT id, total FROM orders ORDER BY total DESC LIMIT 1"
        )
        self.assertEqual(result.rows[0]["total"], 500)

    def test_join(self):
        result = self.run_sql(
            "SELECT customers.name, orders.total FROM customers "
            "JOIN orders ON orders.customer_id = customers.id "
            "WHERE orders.status = 'paid'"
        )
        self.assertEqual(result.row_count, 2)
        self.assertEqual({r["name"] for r in result.rows}, {"Alpha", "Gamma"})

    def test_left_join_keeps_unmatched(self):
        result = self.run_sql(
            "SELECT customers.name, orders.id FROM customers "
            "LEFT JOIN orders ON orders.customer_id = customers.id"
        )
        names = [r["name"] for r in result.rows]
        self.assertIn("Beta", names)  # customer 2 has no orders

    def test_group_by_aggregate(self):
        result = self.run_sql(
            "SELECT status, COUNT(*) FROM orders GROUP BY status ORDER BY status"
        )
        by_status = {r["status"]: r["COUNT(*)"] for r in result.rows}
        self.assertEqual(by_status, {"cancelled": 1, "paid": 2, "pending": 1})

    def test_sum_and_avg(self):
        result = self.run_sql("SELECT SUM(total), AVG(total) FROM orders")
        self.assertEqual(result.rows[0]["SUM(total)"], 980)
        self.assertEqual(result.rows[0]["AVG(total)"], 245.0)

    def test_in_between_like(self):
        self.assertEqual(
            self.run_sql("SELECT id FROM orders WHERE status IN ('paid')").row_count, 2
        )
        self.assertEqual(
            self.run_sql("SELECT id FROM orders WHERE total BETWEEN 90 AND 400").row_count, 2
        )
        self.assertEqual(
            self.run_sql("SELECT id FROM products WHERE sku LIKE 'A-%'").row_count, 1
        )

    def test_distinct(self):
        result = self.run_sql("SELECT DISTINCT country FROM customers")
        self.assertEqual(result.row_count, 3)

    def test_alias(self):
        result = self.run_sql("SELECT name AS label FROM customers WHERE id = 1")
        self.assertEqual(result.rows, [{"label": "Alpha"}])

    def test_missing_table_data(self):
        with self.assertRaises(ExecutionError):
            self.run_sql("SELECT id FROM ghosts")


class TestAdvisorAndWorkload(unittest.TestCase):
    def setUp(self):
        self.catalog = demo_catalog()

    def test_advise_filter_column(self):
        recs = advise_for_query(
            self.catalog,
            parse_query("SELECT id FROM orders WHERE customer_id = 1"),
        )
        self.assertEqual(len(recs), 1)
        self.assertIn("CREATE INDEX", recs[0].ddl)
        self.assertIn("customer_id", recs[0].ddl)

    def test_no_advice_when_index_exists(self):
        recs = advise_for_query(
            self.catalog, parse_query("SELECT id FROM customers WHERE id = 1")
        )
        self.assertEqual(recs, [])

    def test_composite_index_equality_first(self):
        recs = advise_for_query(
            self.catalog,
            parse_query(
                "SELECT id FROM orders WHERE total > 10 AND customer_id = 1"
            ),
        )
        self.assertEqual(recs[0].columns[0], "customer_id")

    def test_workload_advice_merges_and_weights(self):
        workload = demo_workload()
        recs = advise_for_workload(self.catalog, workload.parsed())
        self.assertTrue(recs)
        benefits = [r.estimated_benefit for r in recs]
        self.assertEqual(benefits, sorted(benefits, reverse=True))

    def test_unused_indexes(self):
        self.catalog.add_index(Index("idx_orders_status", "orders", ("status",)))
        workload = Workload()
        workload.add("SELECT id FROM orders WHERE customer_id = 1", 10)
        unused = unused_indexes(self.catalog, workload.parsed())
        self.assertTrue(any("idx_orders_status" in r.ddl for r in unused))

    def test_workload_analysis(self):
        summary = demo_workload().analyze()
        self.assertEqual(summary["queries"], 5)
        self.assertGreater(summary["executions"], 5000)
        self.assertEqual(summary["hot_tables"][0][0], "orders")

    def test_lab_workload_report(self):
        lab = OptimizerLab.demo()
        report = lab.workload_report()
        self.assertIn("recommendations", report)
        self.assertIn("Hot tables", lab.workload_report(fmt="markdown"))


if __name__ == "__main__":
    unittest.main()
