"""Selectivity estimation and histogram statistics."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .utils import clamp, short_column


@dataclass
class Histogram:
    buckets: list = field(default_factory=list)  # list of (low, high, count)
    total: int = 0

    @classmethod
    def from_values(cls, values, bucket_count=10):
        numeric = sorted(v for v in values if isinstance(v, (int, float)))
        if not numeric:
            return cls([], 0)
        bucket_count = max(1, min(bucket_count, len(numeric)))
        size = len(numeric) / bucket_count
        buckets = []
        for i in range(bucket_count):
            start = int(i * size)
            end = int((i + 1) * size) if i < bucket_count - 1 else len(numeric)
            chunk = numeric[start:end]
            if chunk:
                buckets.append((chunk[0], chunk[-1], len(chunk)))
        return cls(buckets, len(numeric))

    def selectivity_below(self, value):
        if not self.total:
            return 0.5
        count = 0.0
        for low, high, n in self.buckets:
            if value >= high:
                count += n
            elif value > low:
                span = (high - low) or 1
                count += n * (value - low) / span
                break
            else:
                break
        return clamp(count / self.total, 0.0, 1.0)


def column_selectivity(column, predicate, default=0.1):
    """Estimate fraction of rows surviving one predicate."""
    op = predicate.operator.upper()
    if column is None:
        return default
    distinct = max(1, column.distinct_count)
    if op == "=":
        return clamp(1.0 / distinct, 0.000001, 1.0)
    if op in ("!=", "<>"):
        return clamp(1.0 - 1.0 / distinct, 0.01, 1.0)
    if op == "IN":
        n = len(predicate.value) if isinstance(predicate.value, list) else 1
        return clamp(n / distinct, 0.000001, 1.0)
    if op == "IS NULL":
        return clamp(column.null_fraction or 0.01, 0.0001, 1.0)
    if op == "IS NOT NULL":
        return clamp(1.0 - (column.null_fraction or 0.0), 0.01, 1.0)
    if op == "LIKE":
        pattern = str(predicate.value)
        if pattern.startswith("%"):
            return 0.25
        return 0.05
    if op == "BETWEEN":
        lo, hi = predicate.value
        if isinstance(lo, (int, float)) and isinstance(column.min_value, (int, float)) \
                and isinstance(column.max_value, (int, float)) and column.max_value > column.min_value:
            span = column.max_value - column.min_value
            return clamp((hi - lo) / span, 0.001, 1.0)
        return 0.25
    if op in ("<", "<=", ">", ">="):
        value = predicate.value
        if isinstance(value, (int, float)) and isinstance(column.min_value, (int, float)) \
                and isinstance(column.max_value, (int, float)) and column.max_value > column.min_value:
            frac = (value - column.min_value) / (column.max_value - column.min_value)
            frac = clamp(frac, 0.001, 0.999)
            return frac if op in ("<", "<=") else 1.0 - frac
        return 0.33
    return default


def combined_selectivity(catalog, query, table_name, default=0.1):
    """Product of selectivities of predicates owned by one table."""
    table = catalog.tables.get(table_name)
    if table is None:
        return 1.0
    result = 1.0
    for pred in query.predicates:
        owner = catalog.find_column_owner(pred.column, query.tables)
        if owner != table_name:
            continue
        result *= column_selectivity(table.column(short_column(pred.column)), pred, default)
    return clamp(result, 0.000001, 1.0)


def estimate_rows(catalog, query, table_name, default=0.1):
    table = catalog.get_table(table_name)
    sel = combined_selectivity(catalog, query, table_name, default)
    return max(1.0, table.row_count * sel)


def analyze_rows(rows, column):
    values = [r.get(column) for r in rows]
    non_null = [v for v in values if v is not None]
    counter = Counter(non_null)
    return {
        "column": column,
        "rows": len(rows),
        "nulls": len(values) - len(non_null),
        "distinct": len(counter),
        "most_common": counter.most_common(5),
        "min": min(non_null) if non_null and all(isinstance(v, (int, float, str)) for v in non_null) else None,
        "max": max(non_null) if non_null and all(isinstance(v, (int, float, str)) for v in non_null) else None,
    }
