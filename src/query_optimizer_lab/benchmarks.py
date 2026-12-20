"""Micro-benchmarks: planning latency and execution throughput."""
from __future__ import annotations

import statistics
import time

from .executor import execute
from .parser import parse_query


def benchmark_planning(lab, sql, iterations=50):
    samples = []
    for _ in range(iterations):
        started = time.perf_counter()
        query = parse_query(sql)
        lab.planner.plan(query)
        samples.append((time.perf_counter() - started) * 1000)
    return {
        "iterations": iterations,
        "mean_ms": round(statistics.mean(samples), 4),
        "median_ms": round(statistics.median(samples), 4),
        "p95_ms": round(sorted(samples)[int(0.95 * (len(samples) - 1))], 4),
        "min_ms": round(min(samples), 4),
        "max_ms": round(max(samples), 4),
    }


def benchmark_execution(sql, data, iterations=20):
    query = parse_query(sql)
    samples, rows = [], 0
    for _ in range(iterations):
        started = time.perf_counter()
        result = execute(query, data)
        samples.append((time.perf_counter() - started) * 1000)
        rows = result.row_count
    return {
        "iterations": iterations,
        "rows": rows,
        "mean_ms": round(statistics.mean(samples), 4),
        "median_ms": round(statistics.median(samples), 4),
    }


def generate_rows(table, count, seed=42):
    """Deterministic synthetic rows for a catalog table (LCG, no imports)."""
    state = seed

    def rnd(mod):
        nonlocal state
        state = (1103515245 * state + 12345) % (2 ** 31)
        return state % mod

    rows = []
    for i in range(count):
        row = {}
        for col in table.columns:
            if col.name == "id" or col.name.endswith("_id"):
                row[col.name] = i + 1 if col.name == "id" else rnd(max(2, count // 10)) + 1
            elif col.data_type in ("integer", "numeric"):
                row[col.name] = rnd(10000)
            elif col.data_type == "date":
                row[col.name] = f"202{ rnd(6) }-0{rnd(9) + 1}-15"
            else:
                row[col.name] = f"{col.name}_{rnd(max(2, col.distinct_count))}"
        rows.append(row)
    return rows
