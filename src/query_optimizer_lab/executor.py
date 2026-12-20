"""In-memory executor so plans can be checked against real rows.

Rows are dicts; during joins keys become ``table.column`` so identically
named columns from different tables never collide.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from .errors import ExecutionError
from .utils import short_column


@dataclass
class ExecutionResult:
    rows: list = field(default_factory=list)
    rows_scanned: int = 0
    elapsed_ms: float = 0.0

    @property
    def row_count(self):
        return len(self.rows)

    def to_dict(self):
        return {
            "rows": self.rows,
            "row_count": self.row_count,
            "rows_scanned": self.rows_scanned,
            "elapsed_ms": round(self.elapsed_ms, 3),
        }


def _qualify(table, rows):
    return [{f"{table}.{k}": v for k, v in row.items()} for row in rows]


def _lookup(row, column):
    if column in row:
        return row[column]
    short = short_column(column)
    matches = [v for k, v in row.items() if short_column(k) == short]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ExecutionError(f"column not present in row: {column}")
    return matches[0]


def _like(value, pattern):
    regex = "^" + re.escape(str(pattern)).replace("%", ".*").replace("_", ".") + "$"
    return re.match(regex, str(value), re.I) is not None


def predicate_matches(row, predicate):
    # constant predicate
    if re.fullmatch(r"\d+(\.\d+)?", str(predicate.column).strip()):
        left = float(predicate.column)
        right = float(predicate.value)
        return {
            "=": left == right, "!=": left != right, "<>": left != right,
            "<": left < right, "<=": left <= right, ">": left > right,
            ">=": left >= right,
        }[predicate.operator]
    value = _lookup(row, predicate.column)
    op = predicate.operator.upper()
    target = predicate.value
    if op == "IS NULL":
        return value is None
    if op == "IS NOT NULL":
        return value is not None
    if value is None:
        return False
    if op == "=":
        return value == target
    if op in ("!=", "<>"):
        return value != target
    if op == "<":
        return value < target
    if op == "<=":
        return value <= target
    if op == ">":
        return value > target
    if op == ">=":
        return value >= target
    if op == "IN":
        return value in target
    if op == "BETWEEN":
        return target[0] <= value <= target[1]
    if op == "LIKE":
        return _like(value, target)
    raise ExecutionError(f"unsupported operator: {op}")


def _aggregate(expr, rows):
    m = re.match(r"(?i)^(COUNT|SUM|AVG|MIN|MAX)\s*\(\s*([^)]+)\)", expr.strip())
    if not m:
        raise ExecutionError(f"unsupported aggregate: {expr}")
    func, inner = m.group(1).upper(), m.group(2).strip()
    if func == "COUNT" and inner == "*":
        return len(rows)
    values = [_lookup(r, inner) for r in rows]
    values = [v for v in values if v is not None]
    if func == "COUNT":
        return len(values)
    if not values:
        return None
    if func == "SUM":
        return sum(values)
    if func == "AVG":
        return sum(values) / len(values)
    if func == "MIN":
        return min(values)
    if func == "MAX":
        return max(values)
    raise ExecutionError(func)


def _output_name(expr):
    m = re.split(r"(?i)\s+AS\s+", expr.strip())
    if len(m) == 2:
        return m[1].strip()
    agg = re.match(r"(?i)^(COUNT|SUM|AVG|MIN|MAX)\s*\(\s*([^)]+)\)", expr.strip())
    if agg:
        inner = agg.group(2).strip()
        return f"{agg.group(1).upper()}({short_column(inner) if inner != '*' else '*'})"
    return short_column(expr.strip())


def execute(query, data):
    started = time.perf_counter()
    if query.from_table not in data:
        raise ExecutionError(f"no data for table: {query.from_table}")
    rows = _qualify(query.from_table, data[query.from_table])
    scanned = len(rows)

    for join in query.joins:
        if join.table not in data:
            raise ExecutionError(f"no data for table: {join.table}")
        inner = _qualify(join.table, data[join.table])
        scanned += len(inner)
        joined = []
        for left_row in rows:
            matched = False
            for right_row in inner:
                merged = {**left_row, **right_row}
                try:
                    if _lookup(merged, join.left) == _lookup(merged, join.right):
                        joined.append(merged)
                        matched = True
                except ExecutionError:
                    continue
            if not matched and join.join_type == "LEFT":
                nulls = {k: None for k in (inner[0] if inner else {})}
                joined.append({**left_row, **nulls})
        rows = joined

    rows = [r for r in rows if all(predicate_matches(r, p) for p in query.predicates)]

    # grouping / aggregation
    if query.is_aggregate:
        groups = {}
        order = []
        for row in rows:
            key = tuple(_lookup(row, c) for c in query.group_by)
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append(row)
        if not query.group_by and not order:
            order = [()]
            groups[()] = []
        projected = []
        for key in order:
            group_rows = groups[key]
            out = {}
            for expr in query.select_columns:
                if "(" in expr:
                    out[_output_name(expr)] = _aggregate(expr, group_rows)
                else:
                    out[_output_name(expr)] = (
                        _lookup(group_rows[0], expr) if group_rows else None
                    )
            projected.append(out)
        rows = projected
    else:
        projected = []
        for row in rows:
            if query.select_columns == ["*"]:
                projected.append({short_column(k): v for k, v in row.items()})
            else:
                projected.append({
                    _output_name(expr): _lookup(row, expr.split()[0])
                    for expr in query.select_columns
                })
        rows = projected

    if query.distinct:
        seen, unique = set(), []
        for row in rows:
            key = tuple(sorted(row.items(), key=lambda kv: kv[0]))
            # values may be unhashable in theory; str() keeps it safe
            key = tuple((k, str(v)) for k, v in key)
            if key not in seen:
                seen.add(key)
                unique.append(row)
        rows = unique

    for column, descending in reversed(query.order_by):
        name = short_column(column)
        rows.sort(
            key=lambda r, n=name: (r.get(n) is None, r.get(n)),
            reverse=descending,
        )

    if query.limit is not None:
        rows = rows[: query.limit]

    return ExecutionResult(
        rows=rows, rows_scanned=scanned,
        elapsed_ms=(time.perf_counter() - started) * 1000,
    )
