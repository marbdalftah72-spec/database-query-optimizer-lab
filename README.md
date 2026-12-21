# Database Query Optimizer Lab

A runnable, **Python-standard-library-only** laboratory that shows how a
relational database turns SQL text into an execution plan — and how it can be
made faster. It parses SQL, validates it against a schema catalog, applies
logical rewrite rules, chooses a physical plan with a cost model, recommends
indexes from single queries and whole workloads, executes queries on
in-memory data, caches plans, persists state to JSON, and renders reports as
text, Markdown, or JSON.

No third-party packages, no network, no database server required.

## Quick start

```bash
cd database-query-optimizer-lab
PYTHONPATH=src python3 -m query_optimizer_lab demo
PYTHONPATH=src python3 -m query_optimizer_lab analyze \
  "SELECT id, total FROM orders WHERE customer_id = 42 AND status = 'paid'"
PYTHONPATH=src python3 -m query_optimizer_lab explain \
  "SELECT customers.name, SUM(orders.total) FROM customers \
   JOIN orders ON orders.customer_id = customers.id \
   GROUP BY customers.name ORDER BY customers.name LIMIT 10"
PYTHONPATH=src python3 -m query_optimizer_lab execute \
  "SELECT id, total FROM orders WHERE total > 100 ORDER BY total DESC"
PYTHONPATH=src python3 -m query_optimizer_lab advise \
  "SELECT id FROM orders WHERE customer_id = 1"
PYTHONPATH=src python3 -m query_optimizer_lab workload
PYTHONPATH=src python3 -m query_optimizer_lab benchmark
PYTHONPATH=src python3 -m query_optimizer_lab catalog
```

Or install it (still zero dependencies):

```bash
pip install .
query-optimizer-lab demo
```

## Python API

```python
from query_optimizer_lab import OptimizerLab

lab = OptimizerLab.demo()

analysis = lab.analyze("SELECT id, total FROM orders WHERE status = 'paid'")
print(analysis["total_cost"], analysis["operators"])
print(lab.explain("SELECT id FROM customers WHERE id = 7"))   # IndexScan
print(lab.optimize("SELECT * FROM products WHERE 1 = 1").sql) # rewritten
rows = lab.execute("SELECT status, COUNT(*) FROM orders GROUP BY status")
print(rows.rows)
for rec in lab.advise("SELECT id FROM orders WHERE customer_id = 1"):
    print(rec.ddl, rec.reason)
print(lab.report("SELECT id FROM orders", fmt="markdown"))
print(lab.workload_report(fmt="markdown"))
```

## What is inside

| Subsystem | Module | What it does |
|---|---|---|
| Parser | `parser.py` | SELECT / JOIN / WHERE / GROUP BY / ORDER BY / LIMIT, IN, BETWEEN, LIKE, IS NULL |
| Catalog | `catalog.py` | Tables, columns, indexes, row/page counts, demo schema + demo data |
| Statistics | `stats.py` | Selectivity estimation per operator, histograms, column profiling |
| Cost model | `cost_model.py` | Seq/index scan, nested-loop, hash join (with spill), sort, aggregate |
| Validator | `validator.py` | Unknown tables/columns, GROUP BY checks, anti-pattern warnings |
| Rewrite rules | `optimizer.py` | Constant folding, predicate pushdown, projection pruning, join reordering, sort elimination, limit pushdown |
| Planner | `planner.py` | Cost-based scan/join choice, aggregate/sort/limit nodes, baseline comparison |
| Index advisor | `index_advisor.py` | Filter/join/sort index advice, workload merging, unused-index detection |
| Executor | `executor.py` | Real in-memory execution: joins, filters, aggregates, distinct, sort, limit |
| Workload | `workload.py` | Fingerprints, hot tables/columns, execution weighting |
| Plan cache | `cache.py` | LRU cache keyed by literal-insensitive query fingerprint |
| Persistence | `persistence.py` | Atomic JSON save/load of catalog, workload, config, full state |
| Reporting | `reporting.py` | Text / Markdown / JSON analysis and workload reports |
| Benchmarks | `benchmarks.py` | Planning latency percentiles, execution timing, synthetic row generation |
| Config | `config.py` | Validated cost constants and planner switches |
| API + CLI | `api.py`, `cli.py` | One facade object; eleven CLI subcommands |

## Supported SQL

```sql
SELECT [DISTINCT] col, COUNT(*), SUM(amount)
FROM table
[INNER|LEFT|RIGHT JOIN table ON a.col = b.col]...
[WHERE col op literal [AND ...]]        -- =, !=, <, >, <=, >=,
                                         -- IN (...), BETWEEN a AND b,
                                         -- LIKE 'pat%', IS [NOT] NULL
[GROUP BY cols]
[ORDER BY col [ASC|DESC], ...]
[LIMIT n]
```

## Demo schema

`customers` (50k rows), `products` (8k), `orders` (400k),
`order_items` (1.2M), `payments` (390k) — with primary-key indexes only, so
the advisor has real work to do (for example `orders.customer_id`).

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The suite covers parsing, selectivity, costing, every rewrite rule, planner
choices, execution semantics, index advice, workload analysis, caching,
persistence round-trips, reporting formats, the API facade, and the CLI.

## Project layout

```
src/query_optimizer_lab/   22 modules (see table above)
tests/                     unittest suite (50+ tests)
docs/                      architecture, usage, API, optimization rules
examples/demo.py           runnable end-to-end example
pyproject.toml             packaging, console script, zero dependencies
```

## Documentation

- [Architecture](docs/architecture.md)
- [Usage guide](docs/usage.md)
- [API reference](docs/api.md)
- [Optimization rules](docs/optimization_rules.md)

## Author

Ammar Abdel Fattah (عمار عبد الفتاح) — AI Engineer

## License

MIT — see [LICENSE](LICENSE).


---

## 🖼️ Project Snapshot

![Query Optimizer Lab cover](https://capsule-render.vercel.app/api?type=waving&color=0:42275a,100:734b6d&height=160&section=header&text=Query%20Optimizer%20Lab&fontSize=38&fontColor=ffffff&animation=fadeIn)

![Query Optimizer Lab repository card](https://github-readme-stats.vercel.app/api/pin/?username=marbdalftah72-spec&repo=database-query-optimizer-lab&theme=tokyonight&hide_border=true)

[🌐 Portfolio](https://marbdalftah72-spec.github.io/portfolio/) · [🐙 GitHub Profile](https://github.com/marbdalftah72-spec)
