"""Command-line interface.

Examples:
  python -m query_optimizer_lab demo
  python -m query_optimizer_lab analyze "SELECT id FROM orders WHERE status = 'paid'"
  python -m query_optimizer_lab explain "SELECT ..." --format markdown
  python -m query_optimizer_lab execute "SELECT id, total FROM orders WHERE total > 100"
  python -m query_optimizer_lab advise "SELECT id FROM orders WHERE customer_id = 1"
  python -m query_optimizer_lab workload
  python -m query_optimizer_lab benchmark
  python -m query_optimizer_lab catalog
"""
from __future__ import annotations

import argparse
import json
import sys

from .api import OptimizerLab
from .benchmarks import benchmark_execution, benchmark_planning
from .catalog import demo_data
from .errors import OptimizerError
from .persistence import load_state, save_state

DEMO_SQL = (
    "SELECT customers.name, SUM(orders.total) FROM customers "
    "JOIN orders ON orders.customer_id = customers.id "
    "WHERE customers.country = 'EG' AND orders.status = 'paid' "
    "GROUP BY customers.name ORDER BY customers.name LIMIT 10"
)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="query-optimizer-lab",
        description="Database Query Optimizer Lab: parse, plan, optimize, "
                    "execute, and advise on SQL queries.",
    )
    parser.add_argument("--state", help="JSON state file (catalog+workload+config)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="run the built-in end-to-end demo")
    sub.add_parser("catalog", help="show the demo catalog summary")
    sub.add_parser("workload", help="analyze the demo workload")

    for name, help_text in (
        ("analyze", "full analysis report"),
        ("explain", "show the chosen plan"),
        ("optimize", "show rewritten SQL and rules applied"),
        ("validate", "validate a query against the catalog"),
        ("advise", "index recommendations for one query"),
        ("execute", "run the query on demo data"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("sql", help="SQL SELECT statement")
        cmd.add_argument("--format", choices=("text", "markdown", "json"),
                         default="text")

    bench = sub.add_parser("benchmark", help="planning/execution micro-benchmarks")
    bench.add_argument("--iterations", type=int, default=50)

    save = sub.add_parser("save-state", help="save demo state to a JSON file")
    save.add_argument("path")
    return parser


def _lab(args):
    if getattr(args, "state", None):
        catalog, workload, config = load_state(args.state)
        lab = OptimizerLab(catalog=catalog, config=config)
        lab.workload = workload
        return lab
    return OptimizerLab.demo()


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        lab = _lab(args)
        command = args.command

        if command == "demo":
            print(lab.report(DEMO_SQL))
            print("\nExecution on demo data:")
            result = lab.execute(
                "SELECT customers.name, orders.total FROM customers "
                "JOIN orders ON orders.customer_id = customers.id "
                "WHERE orders.status = 'paid' ORDER BY orders.total DESC"
            )
            for row in result.rows:
                print(f"  {row}")
            print(f"({result.row_count} rows, scanned {result.rows_scanned})")
            print("\nWorkload recommendations:")
            for rec in lab.workload_report()["recommendations"]:
                print(f"  {rec['ddl']}  -- benefit {rec['estimated_benefit']}")
        elif command == "catalog":
            print(json.dumps(lab.catalog_summary(), indent=2))
        elif command == "workload":
            print(lab.workload_report(fmt="markdown"))
        elif command == "analyze":
            print(lab.report(args.sql, fmt=args.format))
        elif command == "explain":
            if args.format == "json":
                print(json.dumps(lab.plan(args.sql).to_dict(), indent=2))
            else:
                print(lab.explain(args.sql))
        elif command == "optimize":
            result = lab.optimize(args.sql)
            if args.format == "json":
                print(json.dumps(result.to_dict(), indent=2))
            else:
                print(result.sql)
                for note in result.notes:
                    print(f"  - {note}")
        elif command == "validate":
            report = lab.validate(args.sql)
            print(json.dumps(report.to_dict(), indent=2))
            return 0 if report.valid else 1
        elif command == "advise":
            recs = [r.to_dict() for r in lab.advise(args.sql)]
            if args.format == "json":
                print(json.dumps(recs, indent=2))
            elif recs:
                for rec in recs:
                    print(f"{rec['ddl']}  -- {rec['reason']}")
            else:
                print("No index recommendations.")
        elif command == "execute":
            result = lab.execute(args.sql)
            if args.format == "json":
                print(json.dumps(result.to_dict(), indent=2, default=str))
            else:
                for row in result.rows:
                    print(row)
                print(f"({result.row_count} rows, scanned {result.rows_scanned}, "
                      f"{result.elapsed_ms:.2f} ms)")
        elif command == "benchmark":
            print(json.dumps({
                "planning": benchmark_planning(lab, DEMO_SQL, args.iterations),
                "execution": benchmark_execution(
                    "SELECT id, total FROM orders WHERE total > 100",
                    demo_data(), min(args.iterations, 50),
                ),
            }, indent=2))
        elif command == "save-state":
            save_state(lab.catalog, lab.workload, lab.config, args.path)
            print(f"saved state to {args.path}")
        return 0
    except OptimizerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        for issue in getattr(exc, "issues", []):
            print(f"  - {issue}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
