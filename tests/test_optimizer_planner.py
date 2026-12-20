import unittest

from query_optimizer_lab import OptimizerLab
from query_optimizer_lab.catalog import demo_catalog
from query_optimizer_lab.config import OptimizerConfig
from query_optimizer_lab.cost_model import CostModel
from query_optimizer_lab.models import Index
from query_optimizer_lab.optimizer import (
    constant_folding, join_reordering, optimize_query, projection_pruning,
)
from query_optimizer_lab.parser import parse_query
from query_optimizer_lab.planner import Planner


class TestRewrites(unittest.TestCase):
    def setUp(self):
        self.catalog = demo_catalog()

    def test_constant_folding_drops_true(self):
        q, notes = constant_folding(
            parse_query("SELECT id FROM orders WHERE 1 = 1 AND status = 'paid'")
        )
        self.assertEqual(len(q.predicates), 1)
        self.assertTrue(notes)

    def test_constant_folding_flags_false(self):
        q, notes = constant_folding(
            parse_query("SELECT id FROM orders WHERE 1 = 2")
        )
        self.assertEqual(len(q.predicates), 1)
        self.assertTrue(any("always false" in n for n in notes))

    def test_projection_pruning_expands_star(self):
        q, notes = projection_pruning(parse_query("SELECT * FROM products"), self.catalog)
        self.assertIn("sku", q.select_columns)
        self.assertNotIn("*", q.select_columns)

    def test_projection_pruning_dedupes(self):
        q, _ = projection_pruning(
            parse_query("SELECT id, id, sku FROM products"), self.catalog
        )
        self.assertEqual(q.select_columns, ["id", "sku"])

    def test_predicate_ordering_equality_first(self):
        result = optimize_query(
            parse_query("SELECT id FROM orders WHERE total > 10 AND status = 'paid'"),
            self.catalog,
        )
        self.assertEqual(result.query.predicates[0].column, "status")
        self.assertIn("predicate_pushdown", result.applied_rules)

    def test_join_reordering_by_size(self):
        q = parse_query(
            "SELECT orders.id FROM orders "
            "JOIN order_items ON order_items.order_id = orders.id "
            "JOIN payments ON payments.order_id = orders.id"
        )
        reordered, notes = join_reordering(q, self.catalog)
        sizes = [self.catalog.get_table(j.table).row_count for j in reordered.joins]
        self.assertEqual(sizes, sorted(sizes))
        self.assertTrue(notes)

    def test_optimize_does_not_mutate_input(self):
        q = parse_query("SELECT * FROM products WHERE 1 = 1")
        optimize_query(q, self.catalog)
        self.assertEqual(q.select_columns, ["*"])
        self.assertEqual(len(q.predicates), 1)


class TestPlanner(unittest.TestCase):
    def setUp(self):
        self.catalog = demo_catalog()
        self.planner = Planner(self.catalog)

    def test_primary_key_lookup_uses_index(self):
        plan = self.planner.plan(parse_query("SELECT id, name FROM customers WHERE id = 7"))
        self.assertEqual(plan.operator, "IndexScan")

    def test_low_selectivity_uses_seq_scan(self):
        plan = self.planner.plan(
            parse_query("SELECT id FROM orders WHERE status = 'paid'")
        )
        self.assertEqual(plan.operator, "SeqScan")

    def test_adding_index_flips_plan(self):
        sql = "SELECT id, total FROM orders WHERE customer_id = 42"
        self.assertEqual(self.planner.plan(parse_query(sql)).operator, "SeqScan")
        self.catalog.add_index(Index("idx_o_cust", "orders", ("customer_id",)))
        self.assertEqual(self.planner.plan(parse_query(sql)).operator, "IndexScan")

    def test_join_aggregate_sort_limit_nodes(self):
        plan = self.planner.plan(parse_query(
            "SELECT customers.name, SUM(orders.total) FROM customers "
            "JOIN orders ON orders.customer_id = customers.id "
            "GROUP BY customers.name ORDER BY customers.name LIMIT 10"
        ))
        operators = plan.operators()
        self.assertEqual(plan.operator, "Limit")
        self.assertIn("HashAggregate", operators)
        self.assertIn("Sort", operators)
        self.assertTrue(any("Join" in op for op in operators))

    def test_explain_contains_cost(self):
        text = self.planner.plan(parse_query("SELECT id FROM orders")).explain()
        self.assertIn("SeqScan on orders", text)
        self.assertIn("cost=", text)

    def test_alternative_plans_saving(self):
        comparison = self.planner.alternative_plans(
            parse_query("SELECT id FROM customers WHERE id = 7")
        )
        self.assertLess(comparison["chosen_cost"], comparison["baseline_cost"])
        self.assertGreater(comparison["saving_percent"], 0)

    def test_disabled_index_scan(self):
        planner = Planner(self.catalog, OptimizerConfig(enable_index_scan=False))
        plan = planner.plan(parse_query("SELECT id FROM customers WHERE id = 7"))
        self.assertEqual(plan.operator, "SeqScan")

    def test_cost_model_ordering(self):
        costs = CostModel()
        table = self.catalog.get_table("orders")
        self.assertLess(
            costs.index_scan_cost(table, 1), costs.seq_scan_cost(table, 1)
        )
        self.assertGreater(costs.sort_cost(10000), costs.sort_cost(100))

    def test_lab_analyze_shape(self):
        lab = OptimizerLab.demo()
        analysis = lab.analyze("SELECT id FROM orders WHERE customer_id = 1")
        for key in ("sql", "fingerprint", "validation", "plan", "total_cost",
                    "comparison", "recommendations", "rewrite"):
            self.assertIn(key, analysis)
        self.assertTrue(analysis["validation"]["valid"])
        self.assertTrue(analysis["recommendations"])


if __name__ == "__main__":
    unittest.main()
