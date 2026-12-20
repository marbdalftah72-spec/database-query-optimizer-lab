"""Workload capture and analysis: fingerprints, hot tables, hot columns."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .parser import parse_query
from .utils import fingerprint, short_column


@dataclass
class WorkloadEntry:
    sql: str
    frequency: int = 1
    avg_ms: float = 0.0

    def to_dict(self):
        return {"sql": self.sql, "frequency": self.frequency, "avg_ms": self.avg_ms}


@dataclass
class Workload:
    entries: list = field(default_factory=list)

    def add(self, sql, frequency=1, avg_ms=0.0):
        self.entries.append(WorkloadEntry(sql, frequency, avg_ms))
        return self

    def total_executions(self):
        return sum(e.frequency for e in self.entries)

    def parsed(self):
        """List of (Query, frequency); unparseable entries are skipped."""
        result = []
        for entry in self.entries:
            try:
                result.append((parse_query(entry.sql), entry.frequency))
            except Exception:
                continue
        return result

    def analyze(self):
        fingerprints = Counter()
        tables = Counter()
        filter_columns = Counter()
        join_columns = Counter()
        total_cost_weight = 0.0
        for entry in self.entries:
            fingerprints[fingerprint(entry.sql)] += entry.frequency
            total_cost_weight += entry.frequency * entry.avg_ms
        for query, frequency in self.parsed():
            for table in query.tables:
                tables[table] += frequency
            for pred in query.predicates:
                filter_columns[short_column(pred.column)] += frequency
            for join in query.joins:
                join_columns[short_column(join.left)] += frequency
                join_columns[short_column(join.right)] += frequency
        return {
            "queries": len(self.entries),
            "executions": self.total_executions(),
            "distinct_fingerprints": len(fingerprints),
            "hot_tables": tables.most_common(),
            "hot_filter_columns": filter_columns.most_common(),
            "hot_join_columns": join_columns.most_common(),
            "total_time_weight_ms": round(total_cost_weight, 2),
        }

    def to_dict(self):
        return {"entries": [e.to_dict() for e in self.entries]}

    @classmethod
    def from_dict(cls, data):
        return cls(entries=[WorkloadEntry(**e) for e in data.get("entries", [])])


def demo_workload():
    workload = Workload()
    workload.add("SELECT id, total FROM orders WHERE customer_id = 42", 5000, 12.0)
    workload.add("SELECT id, total FROM orders WHERE status = 'paid'", 2000, 30.0)
    workload.add(
        "SELECT customers.name, SUM(orders.total) FROM customers "
        "JOIN orders ON orders.customer_id = customers.id "
        "WHERE customers.country = 'EG' GROUP BY customers.name", 300, 80.0,
    )
    workload.add(
        "SELECT product_id, SUM(quantity) FROM order_items "
        "GROUP BY product_id ORDER BY product_id", 100, 150.0,
    )
    workload.add("SELECT id, sku, price FROM products WHERE category = 'tools'", 800, 5.0)
    return workload
