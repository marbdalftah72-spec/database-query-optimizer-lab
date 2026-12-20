# API reference

## `OptimizerLab`

```python
OptimizerLab(catalog=None, config=None, data=None)
OptimizerLab.demo()          # demo catalog, demo data, demo workload
```

| Method | Returns |
|---|---|
| `parse(sql)` | `Query` |
| `validate(sql)` | `ValidationReport` (`.valid`, `.errors`, `.warnings`) |
| `validate_catalog()` | `ValidationReport` for the schema itself |
| `plan(sql)` | `PlanNode` tree (cached by fingerprint) |
| `explain(sql)` | indented plan text |
| `optimize(sql)` | `RewriteResult` (`.sql`, `.applied_rules`, `.notes`) |
| `analyze(sql)` | dict: validation, rewrite, plan, cost, comparison, advice |
| `report(sql, fmt="text"\|"markdown"\|"json")` | rendered report string |
| `execute(sql, data=None)` | `ExecutionResult` (`.rows`, `.rows_scanned`) |
| `advise(sql)` | list of `Recommendation` (`.ddl`, `.reason`, benefit) |
| `record(sql, frequency, avg_ms)` | add to the workload (chainable) |
| `workload_report(fmt="dict"\|"markdown")` | summary + recommendations |
| `catalog_summary()` | table/row/index counts plus cache stats |

## Models

- `Column(name, data_type, nullable, distinct_count, null_fraction, min, max)`
- `Table(name, columns, row_count, page_count, indexes)`
- `Index(name, table, columns, unique)`
- `Query` — parsed statement; `query.tables`, `query.is_aggregate`
- `PlanNode` — `.total_cost`, `.operators()`, `.explain()`, `.to_dict()`
- `Recommendation` — DDL is generated automatically for `create_index`

## Configuration

`OptimizerConfig` fields: `seq_page_cost`, `random_page_cost`,
`cpu_tuple_cost`, `cpu_operator_cost`, `enable_index_scan`,
`enable_hash_join`, `enable_nested_loop`, `enable_sort`, `work_mem_kb`,
`max_join_tables`, `default_selectivity`, `cache_size`.
Invalid values raise `ValidationError` with an `.issues` list.

## Errors

All errors derive from `OptimizerError`: `ParseError`, `CatalogError`,
`ValidationError`, `ExecutionError`, `PersistenceError`.

## Persistence

`persistence.save_state(catalog, workload, config, path)` and
`load_state(path)` round-trip the whole lab through one JSON file.
Individual `save_catalog` / `save_workload` / `save_config` helpers exist too.
