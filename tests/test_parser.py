import unittest

from query_optimizer_lab.errors import ParseError
from query_optimizer_lab.parser import parse_predicate, parse_query, render_query
from query_optimizer_lab.utils import fingerprint, parse_literal, split_top_level


class TestParser(unittest.TestCase):
    def test_simple_select(self):
        q = parse_query("SELECT id, name FROM customers")
        self.assertEqual(q.from_table, "customers")
        self.assertEqual(q.select_columns, ["id", "name"])

    def test_where_equality_string(self):
        q = parse_query("SELECT id FROM orders WHERE status = 'paid'")
        self.assertEqual(len(q.predicates), 1)
        self.assertEqual(q.predicates[0].value, "paid")

    def test_where_and_numeric(self):
        q = parse_query("SELECT id FROM orders WHERE total > 100 AND customer_id = 3")
        self.assertEqual([p.operator for p in q.predicates], [">", "="])
        self.assertEqual(q.predicates[0].value, 100)

    def test_join(self):
        q = parse_query(
            "SELECT customers.name FROM customers "
            "JOIN orders ON orders.customer_id = customers.id"
        )
        self.assertEqual(q.tables, ["customers", "orders"])
        self.assertEqual(q.joins[0].join_type, "INNER")

    def test_left_join(self):
        q = parse_query(
            "SELECT customers.name FROM customers "
            "LEFT JOIN orders ON orders.customer_id = customers.id"
        )
        self.assertEqual(q.joins[0].join_type, "LEFT")

    def test_group_order_limit(self):
        q = parse_query(
            "SELECT status, COUNT(*) FROM orders GROUP BY status "
            "ORDER BY status DESC LIMIT 5"
        )
        self.assertEqual(q.group_by, ["status"])
        self.assertEqual(q.order_by, [("status", True)])
        self.assertEqual(q.limit, 5)
        self.assertTrue(q.is_aggregate)

    def test_distinct(self):
        q = parse_query("SELECT DISTINCT country FROM customers")
        self.assertTrue(q.distinct)

    def test_in_predicate(self):
        q = parse_query("SELECT id FROM orders WHERE status IN ('paid', 'pending')")
        self.assertEqual(q.predicates[0].operator, "IN")
        self.assertEqual(q.predicates[0].value, ["paid", "pending"])

    def test_between_with_and(self):
        q = parse_query(
            "SELECT id FROM orders WHERE total BETWEEN 10 AND 100 AND status = 'paid'"
        )
        self.assertEqual(len(q.predicates), 2)
        self.assertEqual(q.predicates[0].value, (10, 100))

    def test_is_not_null(self):
        p = parse_predicate("paid_at IS NOT NULL")
        self.assertEqual(p.operator, "IS NOT NULL")

    def test_like(self):
        q = parse_query("SELECT id FROM products WHERE sku LIKE 'A-%'")
        self.assertEqual(q.predicates[0].operator, "LIKE")

    def test_rejects_non_select(self):
        with self.assertRaises(ParseError):
            parse_query("DELETE FROM orders")

    def test_rejects_empty(self):
        with self.assertRaises(ParseError):
            parse_query("   ")

    def test_rejects_missing_from(self):
        with self.assertRaises(ParseError):
            parse_query("SELECT id")

    def test_negative_limit_rejected(self):
        with self.assertRaises(ParseError):
            parse_query("SELECT id FROM orders LIMIT -1")

    def test_render_round_trip(self):
        sql = "SELECT id, total FROM orders WHERE status = 'paid' ORDER BY total DESC LIMIT 3"
        rendered = render_query(parse_query(sql))
        q2 = parse_query(rendered)
        self.assertEqual(q2.limit, 3)
        self.assertEqual(q2.predicates[0].value, "paid")

    def test_fingerprint_masks_literals(self):
        a = fingerprint("SELECT id FROM orders WHERE id = 1")
        b = fingerprint("select  id from orders where id = 99")
        self.assertEqual(a, b)

    def test_parse_literal_types(self):
        self.assertEqual(parse_literal("'x'"), "x")
        self.assertEqual(parse_literal("42"), 42)
        self.assertEqual(parse_literal("4.5"), 4.5)
        self.assertIsNone(parse_literal("NULL"))

    def test_split_top_level_respects_parens(self):
        self.assertEqual(
            split_top_level("COUNT(*), SUM(total), name"),
            ["COUNT(*)", "SUM(total)", "name"],
        )


if __name__ == "__main__":
    unittest.main()
