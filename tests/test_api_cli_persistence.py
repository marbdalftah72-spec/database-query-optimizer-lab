import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from query_optimizer_lab import OptimizerLab
from query_optimizer_lab.benchmarks import (
    benchmark_execution, benchmark_planning, generate_rows,
)
from query_optimizer_lab.cache import PlanCache
from query_optimizer_lab.catalog import demo_catalog, demo_data
from query_optimizer_lab.cli import main
from query_optimizer_lab.errors import PersistenceError
from query_optimizer_lab.persistence import (
    load_catalog, load_state, save_catalog, save_state,
)
from query_optimizer_lab.reporting import analysis_to_markdown, analysis_to_text


class TestCache(unittest.TestCase):
    def test_hit_miss_and_literal_sharing(self):
        cache = PlanCache(capacity=2)
        cache.put("SELECT id FROM orders WHERE id = 1", "plan")
        self.assertEqual(cache.get("SELECT id FROM orders WHERE id = 2"), "plan")
        self.assertIsNone(cache.get("SELECT id FROM products"))
        stats = cache.stats()
        self.assertEqual(stats["hits"], 1)
        self.assertEqual(stats["misses"], 1)

    def test_lru_eviction(self):
        cache = PlanCache(capacity=2)
        cache.put("SELECT a FROM t1", 1)
        cache.put("SELECT b FROM t2", 2)
        cache.put("SELECT c FROM t3", 3)
        self.assertEqual(len(cache), 2)
        self.assertIsNone(cache.get("SELECT a FROM t1"))

    def test_invalidate(self):
        cache = PlanCache()
        cache.put("SELECT id FROM orders", 1)
        cache.invalidate()
        self.assertEqual(len(cache), 0)


class TestPersistence(unittest.TestCase):
    def test_catalog_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "catalog.json")
            save_catalog(demo_catalog(), path)
            loaded = load_catalog(path)
            self.assertEqual(loaded.table_names(), demo_catalog().table_names())

    def test_state_round_trip(self):
        lab = OptimizerLab.demo()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "nested", "state.json")
            save_state(lab.catalog, lab.workload, lab.config, path)
            catalog, workload, config = load_state(path)
            self.assertEqual(catalog.summary(), lab.catalog.summary())
            self.assertEqual(len(workload.entries), len(lab.workload.entries))
            self.assertEqual(config.to_dict(), lab.config.to_dict())

    def test_missing_file_raises(self):
        with self.assertRaises(PersistenceError):
            load_catalog("/nonexistent/definitely/missing.json")


class TestReportingBenchmarks(unittest.TestCase):
    def setUp(self):
        self.lab = OptimizerLab.demo()

    def test_text_and_markdown_reports(self):
        analysis = self.lab.analyze("SELECT id FROM orders WHERE customer_id = 1")
        self.assertIn("Query Analysis", analysis_to_text(analysis))
        self.assertIn("# Query Analysis", analysis_to_markdown(analysis))
        parsed = json.loads(self.lab.report(
            "SELECT id FROM orders WHERE customer_id = 1", fmt="json"
        ))
        self.assertIn("total_cost", parsed)

    def test_benchmarks(self):
        planning = benchmark_planning(
            self.lab, "SELECT id FROM orders WHERE status = 'paid'", iterations=5
        )
        self.assertEqual(planning["iterations"], 5)
        self.assertGreaterEqual(planning["mean_ms"], 0)
        execution = benchmark_execution(
            "SELECT id FROM orders WHERE total > 100", demo_data(), iterations=3
        )
        self.assertEqual(execution["rows"], 2)

    def test_generate_rows_deterministic(self):
        table = demo_catalog().get_table("products")
        rows_a = generate_rows(table, 10, seed=7)
        rows_b = generate_rows(table, 10, seed=7)
        self.assertEqual(rows_a, rows_b)
        self.assertEqual(rows_a[0]["id"], 1)


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_demo(self):
        code, out, _ = self.run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("Query Analysis", out)
        self.assertIn("CREATE INDEX", out)

    def test_analyze_json(self):
        code, out, _ = self.run_cli(
            ["analyze", "SELECT id FROM orders WHERE customer_id = 1",
             "--format", "json"]
        )
        self.assertEqual(code, 0)
        self.assertIn("recommendations", json.loads(out))

    def test_explain_execute_advise(self):
        code, out, _ = self.run_cli(
            ["explain", "SELECT id FROM customers WHERE id = 1"]
        )
        self.assertIn("IndexScan", out)
        code, out, _ = self.run_cli(
            ["execute", "SELECT id, total FROM orders WHERE total > 400"]
        )
        self.assertIn("500", out)
        code, out, _ = self.run_cli(
            ["advise", "SELECT id FROM orders WHERE customer_id = 1"]
        )
        self.assertIn("CREATE INDEX", out)

    def test_validate_exit_codes(self):
        code, _, _ = self.run_cli(["validate", "SELECT id FROM orders"])
        self.assertEqual(code, 0)
        code, _, _ = self.run_cli(["validate", "SELECT nope FROM orders"])
        self.assertEqual(code, 1)

    def test_parse_error_exit_code(self):
        code, _, err = self.run_cli(["analyze", "DELETE FROM orders"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_catalog_workload_benchmark(self):
        for argv in (["catalog"], ["workload"], ["benchmark", "--iterations", "3"]):
            code, out, _ = self.run_cli(argv)
            self.assertEqual(code, 0, argv)
            self.assertTrue(out.strip())

    def test_save_and_load_state_via_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            code, out, _ = self.run_cli(["save-state", path])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(path))
            code, out, _ = self.run_cli(["--state", path, "catalog"])
            self.assertEqual(code, 0)
            self.assertIn("orders", out)


if __name__ == "__main__":
    unittest.main()
