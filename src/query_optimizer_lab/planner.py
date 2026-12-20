"""Cost-based physical planner: scan choice, join method, sort/aggregate."""
from __future__ import annotations

from .config import OptimizerConfig
from .cost_model import CostModel
from .models import PlanNode
from .stats import combined_selectivity, estimate_rows
from .utils import short_column


class Planner:
    def __init__(self, catalog, config=None):
        self.catalog = catalog
        self.config = config or OptimizerConfig()
        self.costs = CostModel(self.config)

    def _usable_index(self, query, table):
        """Index whose leading column has an equality/range predicate or is a
        join key for this table."""
        if not self.config.enable_index_scan:
            return None
        keys = []
        for pred in query.predicates:
            owner = self.catalog.find_column_owner(pred.column, query.tables)
            if owner == table.name and pred.operator.upper() in (
                "=", "IN", "<", "<=", ">", ">=", "BETWEEN",
            ):
                keys.append(short_column(pred.column))
        # A join key only makes an index usable on the inner (joined) side,
        # where the executor probes it once per outer row.
        if table.name != query.from_table:
            for join in query.joins:
                for side in (join.left, join.right):
                    if "." in side and side.split(".")[0] == table.name:
                        keys.append(short_column(side))
        for key in keys:
            index = table.index_on(key)
            if index:
                return index
        return None

    def scan_plan(self, query, table_name, force=None):
        table = self.catalog.get_table(table_name)
        rows = estimate_rows(self.catalog, query, table_name,
                               self.config.default_selectivity)
        index = self._usable_index(query, table)
        seq_cost = self.costs.seq_scan_cost(table, rows)
        if index is not None:
            idx_cost = self.costs.index_scan_cost(table, rows)
            if force == "index" or (force != "seq" and idx_cost < seq_cost):
                return PlanNode(
                    operator="IndexScan", table=table_name,
                    estimated_rows=rows, cost=idx_cost,
                    detail=f"index {index.name} on {', '.join(index.columns)}",
                )
        return PlanNode(
            operator="SeqScan", table=table_name,
            estimated_rows=rows, cost=seq_cost,
            detail=f"selectivity={combined_selectivity(self.catalog, query, table_name, self.config.default_selectivity):.4f}",
        )

    def _join_output_rows(self, left_rows, right_rows, join):
        # FK-style join: output ~ larger side; generic: 10% cross product cap
        left_table = join.left.split(".")[0] if "." in join.left else ""
        right_table = join.right.split(".")[0] if "." in join.right else ""
        distinct = 1000
        for table_name, col in ((left_table, join.left), (right_table, join.right)):
            table = self.catalog.tables.get(table_name)
            if table:
                column = table.column(short_column(col))
                if column:
                    distinct = max(distinct, column.distinct_count)
        return max(1.0, left_rows * right_rows / distinct)

    def plan(self, query):
        node = self.scan_plan(query, query.from_table)
        current_rows = node.estimated_rows
        for join in query.joins:
            inner = self.scan_plan(query, join.table)
            output = self._join_output_rows(current_rows, inner.estimated_rows, join)
            candidates = []
            if self.config.enable_hash_join:
                candidates.append((
                    self.costs.hash_join_cost(inner.estimated_rows, current_rows, output),
                    "HashJoin",
                ))
            if self.config.enable_nested_loop:
                inner_per_row = inner.cost / max(1.0, inner.estimated_rows)
                candidates.append((
                    self.costs.nested_loop_cost(current_rows, inner_per_row, output),
                    "NestedLoopJoin",
                ))
            if not candidates:
                candidates.append((0.0, "NestedLoopJoin"))
            join_cost, operator = min(candidates)
            node = PlanNode(
                operator=operator, table=join.table,
                estimated_rows=output, cost=join_cost,
                detail=f"{join.join_type} JOIN ON {join.left} = {join.right}",
                children=[node, inner],
            )
            current_rows = output

        if query.is_aggregate:
            groups = 100.0
            if query.group_by:
                groups = 1.0
                for col in query.group_by:
                    owner = self.catalog.find_column_owner(col, query.tables)
                    table = self.catalog.tables.get(owner) if owner else None
                    column = table.column(short_column(col)) if table else None
                    groups *= column.distinct_count if column else 100
                groups = min(groups, max(1.0, current_rows))
            node = PlanNode(
                operator="HashAggregate", estimated_rows=groups,
                cost=self.costs.aggregate_cost(current_rows, groups),
                detail="GROUP BY " + ", ".join(query.group_by) if query.group_by else "global aggregate",
                children=[node],
            )
            current_rows = groups

        if query.order_by and self.config.enable_sort:
            sort_rows = current_rows
            node = PlanNode(
                operator="Sort", estimated_rows=sort_rows,
                cost=self.costs.sort_cost(sort_rows),
                detail="ORDER BY " + ", ".join(c for c, _ in query.order_by),
                children=[node],
            )

        if query.limit is not None:
            node = PlanNode(
                operator="Limit", estimated_rows=min(current_rows, query.limit),
                cost=self.costs.limit_cost(current_rows, query.limit),
                detail=f"LIMIT {query.limit}",
                children=[node],
            )
        return node

    def alternative_plans(self, query):
        """Compare the chosen plan against forced-seq-scan baseline."""
        chosen = self.plan(query)
        baseline_cfg = OptimizerConfig.from_dict(
            {**self.config.to_dict(), "enable_index_scan": False,
             "enable_hash_join": False}
        )
        baseline = Planner(self.catalog, baseline_cfg).plan(query)
        return {
            "chosen_cost": round(chosen.total_cost, 2),
            "baseline_cost": round(baseline.total_cost, 2),
            "saving_percent": round(
                100.0 * (baseline.total_cost - chosen.total_cost)
                / baseline.total_cost, 2,
            ) if baseline.total_cost else 0.0,
            "chosen_operators": chosen.operators(),
            "baseline_operators": baseline.operators(),
        }
