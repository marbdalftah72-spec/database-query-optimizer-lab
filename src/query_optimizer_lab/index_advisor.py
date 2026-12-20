"""Recommend indexes from a single query or a weighted workload."""
from __future__ import annotations

import math
from collections import Counter, defaultdict

from .models import Recommendation
from .utils import short_column


def _existing_leading_columns(table):
    return {idx.columns[0] for idx in table.indexes if idx.columns}


def advise_for_query(catalog, query, weight=1.0):
    recommendations = []
    # filter columns grouped by table (equality columns first -> composite)
    by_table = defaultdict(list)
    for pred in query.predicates:
        owner = catalog.find_column_owner(pred.column, query.tables)
        if owner and pred.operator.upper() in ("=", "IN", "<", ">", "<=", ">=", "BETWEEN"):
            col = short_column(pred.column)
            priority = 0 if pred.operator.upper() in ("=", "IN") else 1
            if (priority, col) not in by_table[owner]:
                by_table[owner].append((priority, col))
    for join in query.joins:
        for side in (join.left, join.right):
            if "." in side:
                owner, col = side.split(".", 1)
                if catalog.has_table(owner) and (0, col) not in by_table[owner]:
                    by_table[owner].append((0, col))
    for table_name, cols in by_table.items():
        table = catalog.tables.get(table_name)
        if table is None or table.row_count < 1000:
            continue
        ordered = [c for _p, c in sorted(cols)]
        if ordered[0] in _existing_leading_columns(table):
            continue
        # Log-scaled score: frequency dominates, table size breaks ties.
        benefit = weight * math.log2(max(2, table.row_count)) / 100.0
        recommendations.append(Recommendation(
            kind="create_index", table=table_name, columns=tuple(ordered[:3]),
            reason=(
                f"{table_name} ({table.row_count} rows) is filtered/joined on "
                f"{', '.join(ordered[:3])} with no index"
            ),
            estimated_benefit=round(benefit, 2),
        ))
    # sort columns
    if query.order_by and len(query.tables) == 1:
        table = catalog.tables.get(query.from_table)
        col = short_column(query.order_by[0][0])
        if table and table.row_count >= 1000 and col not in _existing_leading_columns(table):
            if not any(r.table == table.name and r.columns[:1] == (col,)
                       for r in recommendations):
                recommendations.append(Recommendation(
                    kind="create_index", table=table.name, columns=(col,),
                    reason=f"ORDER BY {col} on {table.name} currently needs a sort",
                    estimated_benefit=round(
                        weight * math.log2(max(2, table.row_count)) / 500.0, 2
                    ),
                ))
    return recommendations


def advise_for_workload(catalog, weighted_queries):
    """weighted_queries: iterable of (Query, frequency). Merges duplicates."""
    merged = {}
    for query, frequency in weighted_queries:
        for rec in advise_for_query(catalog, query, weight=frequency):
            key = (rec.table, rec.columns)
            if key in merged:
                merged[key].estimated_benefit = round(
                    merged[key].estimated_benefit + rec.estimated_benefit, 2
                )
            else:
                merged[key] = rec
    return sorted(merged.values(), key=lambda r: -r.estimated_benefit)


def unused_indexes(catalog, weighted_queries):
    used = Counter()
    for query, frequency in weighted_queries:
        for pred in query.predicates:
            owner = catalog.find_column_owner(pred.column, query.tables)
            if owner:
                used[(owner, short_column(pred.column))] += frequency
        for join in query.joins:
            for side in (join.left, join.right):
                if "." in side:
                    owner, col = side.split(".", 1)
                    used[(owner, col)] += frequency
    recommendations = []
    for table in catalog.tables.values():
        for index in table.indexes:
            if index.unique:
                continue
            leading = index.columns[0] if index.columns else ""
            if used.get((table.name, leading), 0) == 0:
                recommendations.append(Recommendation(
                    kind="drop_index", table=table.name, columns=index.columns,
                    reason=f"index {index.name} is never used by this workload",
                    ddl=f"DROP INDEX {index.name};",
                ))
    return recommendations
