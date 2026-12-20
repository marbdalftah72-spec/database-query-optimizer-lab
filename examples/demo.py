"""Runnable end-to-end example: PYTHONPATH=src python3 examples/demo.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from query_optimizer_lab import Index, OptimizerLab  # noqa: E402


def main():
    lab = OptimizerLab.demo()

    sql = (
        "SELECT customers.name, SUM(orders.total) FROM customers "
        "JOIN orders ON orders.customer_id = customers.id "
        "WHERE customers.country = 'EG' AND orders.status = 'paid' "
        "GROUP BY customers.name ORDER BY customers.name LIMIT 10"
    )
    print(lab.report(sql))

    print("\nBefore index:")
    print(lab.explain("SELECT id, total FROM orders WHERE customer_id = 42"))
    lab.catalog.add_index(Index("idx_orders_customer", "orders", ("customer_id",)))
    lab.cache.invalidate()
    print("\nAfter CREATE INDEX on orders(customer_id):")
    print(lab.explain("SELECT id, total FROM orders WHERE customer_id = 42"))

    print("\nExecution:")
    result = lab.execute(
        "SELECT status, COUNT(*) FROM orders GROUP BY status ORDER BY status"
    )
    for row in result.rows:
        print(" ", row)

    print("\nWorkload report:")
    print(lab.workload_report(fmt="markdown"))


if __name__ == "__main__":
    main()
