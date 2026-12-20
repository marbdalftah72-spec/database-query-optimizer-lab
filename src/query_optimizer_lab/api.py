"""API-like facade: one object wiring every subsystem together.

    lab = OptimizerLab.demo()
    analysis = lab.analyze("SELECT ...")
    print(lab.explain("SELECT ..."))
    rows = lab.execute("SELECT ...")
"""
from __future__ import annotations

from .cache import PlanCache
from .catalog import demo_catalog, demo_data
from .config import OptimizerConfig
from .executor import execute as _execute
from .index_advisor import advise_for_query, advise_for_workload, unused_indexes
from .optimizer import optimize_query
from .parser import parse_query
from .planner import Planner
from .reporting import analysis_to_markdown, analysis_to_text, workload_to_markdown
from .utils import fingerprint
from .validator import validate_catalog, validate_query
from .workload import Workload, demo_workload


class OptimizerLab:
    def __init__(self, catalog=None, config=None, data=None):
        self.catalog = catalog if catalog is not None else demo_catalog()
        self.config = config or OptimizerConfig()
        self.config.validate()
        self.data = data if data is not None else demo_data()
        self.planner = Planner(self.catalog, self.config)
        self.cache = PlanCache(self.config.cache_size)
        self.workload = Workload()

    @classmethod
    def demo(cls):
        lab = cls()
        lab.workload = demo_workload()
        return lab

    # -- parsing / validation -------------------------------------------------
    def parse(self, sql):
        return parse_query(sql)

    def validate(self, sql):
        return validate_query(
            self.catalog, parse_query(sql), self.config.max_join_tables
        )

    def validate_catalog(self):
        return validate_catalog(self.catalog)

    # -- planning -------------------------------------------------------------
    def plan(self, sql):
        cached = self.cache.get(sql)
        if cached is not None:
            return cached
        plan = self.planner.plan(parse_query(sql))
        return self.cache.put(sql, plan)

    def explain(self, sql):
        return self.plan(sql).explain()

    def optimize(self, sql):
        return optimize_query(parse_query(sql), self.catalog)

    # -- full analysis ----------------------------------------------------------
    def analyze(self, sql):
        query = parse_query(sql)
        validation = validate_query(
            self.catalog, query, self.config.max_join_tables
        )
        rewrite = optimize_query(query, self.catalog)
        plan = self.planner.plan(rewrite.query)
        recommendations = advise_for_query(self.catalog, query)
        return {
            "sql": sql,
            "fingerprint": fingerprint(sql),
            "query": query.to_dict(),
            "validation": validation.to_dict(),
            "rewrite": rewrite.to_dict(),
            "plan": plan.to_dict(),
            "plan_explain": plan.explain(),
            "total_cost": round(plan.total_cost, 4),
            "estimated_rows": plan.estimated_rows,
            "operators": plan.operators(),
            "comparison": self.planner.alternative_plans(query),
            "recommendations": [r.to_dict() for r in recommendations],
        }

    def report(self, sql, fmt="text"):
        analysis = self.analyze(sql)
        if fmt == "markdown":
            return analysis_to_markdown(analysis)
        if fmt == "json":
            from .reporting import to_json
            return to_json(analysis)
        return analysis_to_text(analysis)

    # -- execution --------------------------------------------------------------
    def execute(self, sql, data=None):
        return _execute(parse_query(sql), data if data is not None else self.data)

    # -- index advice / workload --------------------------------------------------
    def advise(self, sql):
        return advise_for_query(self.catalog, parse_query(sql))

    def record(self, sql, frequency=1, avg_ms=0.0):
        self.workload.add(sql, frequency, avg_ms)
        return self

    def workload_report(self, fmt="dict"):
        summary = self.workload.analyze()
        recommendations = advise_for_workload(
            self.catalog, self.workload.parsed()
        )
        unused = unused_indexes(self.catalog, self.workload.parsed())
        if fmt == "markdown":
            return workload_to_markdown(
                summary, [r.to_dict() for r in recommendations]
            )
        return {
            "summary": summary,
            "recommendations": [r.to_dict() for r in recommendations],
            "unused_indexes": [r.to_dict() for r in unused],
        }

    def catalog_summary(self):
        return {
            **self.catalog.summary(),
            "tables": self.catalog.table_names(),
            "cache": self.cache.stats(),
        }
