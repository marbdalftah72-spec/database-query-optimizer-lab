"""Semantic validation of parsed queries against a catalog."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .errors import ValidationError
from .utils import short_column

AGGREGATES = ("COUNT", "SUM", "AVG", "MIN", "MAX")


@dataclass
class ValidationReport:
    valid: bool
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def to_dict(self):
        return {"valid": self.valid, "errors": self.errors, "warnings": self.warnings}

    def raise_if_invalid(self):
        if not self.valid:
            raise ValidationError("query validation failed", self.errors)
        return True


def _base_column(expr):
    expr = expr.strip()
    m = re.match(r"(?i)^(COUNT|SUM|AVG|MIN|MAX)\s*\(\s*([^)]+)\)", expr)
    if m:
        inner = m.group(2).strip()
        return None if inner == "*" else inner
    # strip alias
    parts = re.split(r"(?i)\s+AS\s+|\s+", expr)
    return parts[0]


def validate_query(catalog, query, max_join_tables=8):
    errors, warnings = [], []
    for table_name in query.tables:
        if not catalog.has_table(table_name):
            errors.append(f"unknown table: {table_name}")
    if len(query.tables) > max_join_tables:
        errors.append(f"too many tables: {len(query.tables)} > {max_join_tables}")
    if len(set(query.tables)) != len(query.tables):
        warnings.append("same table appears more than once (self-join without aliases)")

    def check_column(expr, context):
        if expr in ("*",) or expr.endswith(".*"):
            return
        col = _base_column(expr)
        if col is None or col == "*":
            return
        if re.fullmatch(r"\d+(\.\d+)?|'[^']*'", col):
            return
        if catalog.find_column_owner(col, query.tables) is None:
            errors.append(f"unknown column in {context}: {col}")

    for col in query.select_columns:
        check_column(col, "SELECT")
        if col == "*":
            warnings.append("SELECT * reads every column; name columns explicitly")
    for pred in query.predicates:
        # constant predicates have a literal on the left; skip those
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", pred.column):
            check_column(pred.column, "WHERE")
    for join in query.joins:
        check_column(join.left, "JOIN")
        check_column(join.right, "JOIN")
    for col in query.group_by:
        check_column(col, "GROUP BY")
    for col, _desc in query.order_by:
        check_column(col, "ORDER BY")

    if query.is_aggregate and query.group_by:
        grouped = {short_column(c) for c in query.group_by}
        for col in query.select_columns:
            base = _base_column(col)
            if base and "(" not in col and short_column(base) not in grouped:
                warnings.append(
                    f"selected column {base} is not in GROUP BY and not aggregated"
                )
    if query.order_by and query.limit is None:
        warnings.append("ORDER BY without LIMIT sorts the full result")
    if query.limit is not None and not query.order_by:
        warnings.append("LIMIT without ORDER BY returns an arbitrary subset")
    if not query.predicates and len(query.tables) == 1:
        table = catalog.tables.get(query.from_table)
        if table and table.row_count > 100000:
            warnings.append(f"full scan of large table {query.from_table} ({table.row_count} rows)")

    return ValidationReport(valid=not errors, errors=errors, warnings=warnings)


def validate_catalog(catalog):
    errors, warnings = [], []
    for table in catalog.tables.values():
        if not table.columns:
            errors.append(f"table {table.name} has no columns")
        names = table.column_names()
        if len(set(names)) != len(names):
            errors.append(f"table {table.name} has duplicate columns")
        for col in table.columns:
            if col.distinct_count < 0:
                errors.append(f"{table.name}.{col.name}: negative distinct_count")
            if not (0 <= col.null_fraction <= 1):
                errors.append(f"{table.name}.{col.name}: null_fraction out of range")
            if col.distinct_count > max(1, table.row_count) and table.row_count:
                warnings.append(
                    f"{table.name}.{col.name}: distinct_count exceeds row_count"
                )
        for idx in table.indexes:
            for col in idx.columns:
                if not table.has_column(col):
                    errors.append(f"index {idx.name} references unknown column {col}")
    return ValidationReport(valid=not errors, errors=errors, warnings=warnings)
