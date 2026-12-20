"""Database Query Optimizer Lab.

A stdlib-only laboratory for SQL parsing, semantic validation, logical
rewrites, cost-based physical planning, index advice, in-memory execution,
workload analysis, caching, persistence, and reporting.
"""
from .api import OptimizerLab
from .catalog import Catalog, demo_catalog, demo_data
from .config import OptimizerConfig
from .errors import (
    CatalogError, ExecutionError, OptimizerError, ParseError,
    PersistenceError, ValidationError,
)
from .models import Column, Index, PlanNode, Query, Recommendation, Table
from .parser import parse_query, render_query

__version__ = "1.0.0"

__all__ = [
    "OptimizerLab", "Catalog", "demo_catalog", "demo_data",
    "OptimizerConfig", "Column", "Index", "PlanNode", "Query",
    "Recommendation", "Table", "parse_query", "render_query",
    "OptimizerError", "ParseError", "CatalogError", "ValidationError",
    "ExecutionError", "PersistenceError", "__version__",
]
