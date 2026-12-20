# Usage guide

All commands run from the project root with `PYTHONPATH=src`, or after
`pip install .` as `query-optimizer-lab`.

## Commands

| Command | Purpose |
|---|---|
| `demo` | End-to-end: analysis, execution, workload advice |
| `analyze "<sql>" [--format text\|markdown\|json]` | Full report |
| `explain "<sql>" [--format json]` | Chosen plan tree with rows and costs |
| `optimize "<sql>"` | Rewritten SQL plus the rules that fired |
| `validate "<sql>"` | JSON validation report; exit 1 when invalid |
| `advise "<sql>"` | Index recommendations for one query |
| `execute "<sql>"` | Run on the built-in demo data |
| `workload` | Markdown report over the demo workload |
| `benchmark [--iterations N]` | Planning/execution timings as JSON |
| `catalog` | Catalog summary as JSON |
| `save-state <path>` | Persist catalog + workload + config |
| `--state <path> <command>` | Run any command against saved state |

## Worked example

```bash
PYTHONPATH=src python3 -m query_optimizer_lab analyze \
  "SELECT id, total FROM orders WHERE customer_id = 42"
```

`orders` has 400,000 rows and no index on `customer_id`, so the planner
chooses a sequential scan and the advisor recommends
`CREATE INDEX idx_orders_customer_id ON orders (customer_id);`.
Add that index through the API and the same query flips to an index scan:

```python
from query_optimizer_lab import OptimizerLab, Index

lab = OptimizerLab.demo()
lab.catalog.add_index(Index("idx_orders_customer", "orders", ("customer_id",)))
lab.cache.invalidate()
print(lab.explain("SELECT id, total FROM orders WHERE customer_id = 42"))
```

## Custom catalogs

```python
from query_optimizer_lab import Catalog, Column, OptimizerLab

catalog = Catalog()
catalog.create_table("events", [
    Column("id", "integer", False, 100000),
    Column("kind", "text", True, 12),
], row_count=100000)
lab = OptimizerLab(catalog=catalog, data={"events": [{"id": 1, "kind": "click"}]})
print(lab.execute("SELECT kind, COUNT(*) FROM events GROUP BY kind").rows)
```
