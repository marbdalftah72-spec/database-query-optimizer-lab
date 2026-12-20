"""Logical rewrite rules. Each rule returns (query, notes) and never mutates
its input, so rules can be composed and tested independently."""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from .parser import render_query
from .utils import short_column


@dataclass
class RewriteResult:
    query: object
    sql: str
    applied_rules: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    def to_dict(self):
        return {
            "sql": self.sql,
            "applied_rules": self.applied_rules,
            "notes": self.notes,
        }


def _is_constant(pred):
    return bool(re.fullmatch(r"\d+(\.\d+)?", str(pred.column).strip()))


def _eval_constant(pred):
    left = float(pred.column)
    right = float(pred.value)
    return {
        "=": left == right, "!=": left != right, "<>": left != right,
        "<": left < right, "<=": left <= right, ">": left > right, ">=": left >= right,
    }[pred.operator]


def constant_folding(query):
    q = copy.deepcopy(query)
    kept, notes = [], []
    for pred in q.predicates:
        if _is_constant(pred) and isinstance(pred.value, (int, float)):
            outcome = _eval_constant(pred)
            notes.append(f"folded constant predicate {pred.raw} -> {outcome}")
            if not outcome:
                kept.append(pred)  # always-false: keep so planner sees empty result
                notes.append("predicate is always false; result is empty")
            # always-true predicates are dropped
        else:
            kept.append(pred)
    q.predicates = kept
    return q, notes


def predicate_pushdown(query, catalog):
    """Annotate which table each predicate can be pushed to (early filtering)."""
    q = copy.deepcopy(query)
    notes = []
    # most selective-looking predicates first (equality before ranges)
    rank = {"=": 0, "IN": 1, "IS NULL": 2, "BETWEEN": 3, "<": 4, ">": 4,
            "<=": 4, ">=": 4, "LIKE": 5, "!=": 6, "<>": 6}
    before = [str(p) for p in q.predicates]
    q.predicates.sort(key=lambda p: rank.get(p.operator.upper(), 7))
    if [str(p) for p in q.predicates] != before:
        notes.append("reordered predicates: equality filters evaluated first")
    for pred in q.predicates:
        owner = catalog.find_column_owner(pred.column, q.tables) if catalog else None
        if owner:
            notes.append(f"push {pred.column} {pred.operator} down to scan of {owner}")
    return q, notes


def projection_pruning(query, catalog):
    q = copy.deepcopy(query)
    notes = []
    if q.select_columns == ["*"] and catalog is not None:
        table = catalog.tables.get(q.from_table)
        if table:
            needed = []
            for col in table.column_names():
                needed.append(col)
            notes.append(
                f"expanded SELECT * to {len(needed)} explicit columns of {q.from_table}"
            )
            q.select_columns = needed
    # drop duplicate select columns, preserving order
    seen, deduped = set(), []
    for col in q.select_columns:
        if col not in seen:
            seen.add(col)
            deduped.append(col)
    if len(deduped) != len(q.select_columns):
        notes.append("removed duplicate select columns")
        q.select_columns = deduped
    return q, notes


def join_reordering(query, catalog):
    """Order joins so smaller (post-filter) tables are joined earlier."""
    q = copy.deepcopy(query)
    notes = []
    if catalog is None or len(q.joins) < 2:
        return q, notes

    def size(join):
        table = catalog.tables.get(join.table)
        return table.row_count if table else 0

    ordered = sorted(q.joins, key=size)
    if [j.table for j in ordered] != [j.table for j in q.joins]:
        notes.append(
            "reordered joins by table size: " + " -> ".join(j.table for j in ordered)
        )
        q.joins = ordered
    return q, notes


def redundant_sort_elimination(query):
    q = copy.deepcopy(query)
    notes = []
    if q.order_by and q.group_by:
        grouped = [short_column(c) for c in q.group_by]
        ordered = [short_column(c) for c, _ in q.order_by]
        if ordered == grouped[: len(ordered)]:
            notes.append("ORDER BY matches GROUP BY prefix; sort can reuse grouping order")
    if len(q.order_by) > 1:
        seen, kept = set(), []
        for col, desc in q.order_by:
            if col not in seen:
                seen.add(col)
                kept.append((col, desc))
        if len(kept) != len(q.order_by):
            notes.append("removed duplicate ORDER BY keys")
            q.order_by = kept
    return q, notes


def limit_pushdown(query):
    q = copy.deepcopy(query)
    notes = []
    if q.limit is not None and q.order_by:
        notes.append(
            f"top-{q.limit} sort: keep only {q.limit} rows during sort (heap)"
        )
    elif q.limit is not None:
        notes.append(f"stop scan after {q.limit} rows (no ORDER BY)")
    return q, notes


def optimize_query(query, catalog=None):
    applied, all_notes = [], []
    steps = [
        ("constant_folding", lambda q: constant_folding(q)),
        ("predicate_pushdown", lambda q: predicate_pushdown(q, catalog)),
        ("projection_pruning", lambda q: projection_pruning(q, catalog)),
        ("join_reordering", lambda q: join_reordering(q, catalog)),
        ("redundant_sort_elimination", lambda q: redundant_sort_elimination(q)),
        ("limit_pushdown", lambda q: limit_pushdown(q)),
    ]
    current = query
    for name, step in steps:
        current, notes = step(current)
        if notes:
            applied.append(name)
            all_notes.extend(notes)
    return RewriteResult(
        query=current, sql=render_query(current),
        applied_rules=applied, notes=all_notes,
    )
