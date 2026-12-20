"""Deterministic cost formulas modelled on classic cost-based optimizers."""
from __future__ import annotations

import math

from .config import OptimizerConfig


class CostModel:
    def __init__(self, config=None):
        self.config = config or OptimizerConfig()

    def seq_scan_cost(self, table, estimated_rows):
        cfg = self.config
        return (
            table.page_count * cfg.seq_page_cost
            + table.row_count * cfg.cpu_tuple_cost
            + estimated_rows * cfg.cpu_operator_cost
        )

    def index_scan_cost(self, table, estimated_rows):
        cfg = self.config
        # B-tree descent + one random page fetch per few matching rows.
        descent = math.log2(max(2, table.row_count)) * cfg.random_page_cost
        fetches = max(1.0, estimated_rows / 4.0) * cfg.random_page_cost
        return descent + fetches + estimated_rows * cfg.cpu_tuple_cost

    def nested_loop_cost(self, outer_rows, inner_cost_per_row, output_rows):
        cfg = self.config
        return (
            outer_rows * inner_cost_per_row
            + outer_rows * cfg.cpu_operator_cost
            + output_rows * cfg.cpu_tuple_cost
        )

    def hash_join_cost(self, build_rows, probe_rows, output_rows):
        cfg = self.config
        spill = 1.0
        build_bytes_kb = build_rows * 0.1
        if build_bytes_kb > self.config.work_mem_kb:
            spill = 1.0 + math.log2(build_bytes_kb / self.config.work_mem_kb)
        return (
            (build_rows + probe_rows) * cfg.cpu_tuple_cost * 3 * spill
            + output_rows * cfg.cpu_tuple_cost
        )

    def sort_cost(self, rows):
        if rows <= 1:
            return 0.0
        return rows * math.log2(rows) * self.config.cpu_operator_cost * 2

    def aggregate_cost(self, rows, groups):
        return rows * self.config.cpu_tuple_cost * 2 + groups * self.config.cpu_tuple_cost

    def limit_cost(self, rows, limit):
        if limit is None:
            return 0.0
        return min(rows, limit) * self.config.cpu_tuple_cost
