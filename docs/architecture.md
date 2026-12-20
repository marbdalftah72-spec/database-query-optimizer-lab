# Architecture

## Pipeline

```
SQL text
  -> parser.parse_query          Query (select, joins, predicates, ...)
  -> validator.validate_query    errors + warnings against the Catalog
  -> optimizer.optimize_query    logical rewrites, each independently tested
  -> planner.Planner.plan        PlanNode tree chosen by the CostModel
  -> index_advisor               CREATE INDEX recommendations
  -> executor.execute            real rows from in-memory data
  -> reporting                   text / Markdown / JSON
```

`api.OptimizerLab` wires the stages together; `cli.main` exposes them as
subcommands. Nothing depends on anything outside the standard library.

## Design choices

- **Deterministic costs.** Every formula in `cost_model.py` is a pure
  function of catalog statistics and `OptimizerConfig`, so plans are
  reproducible and unit-testable.
- **Selectivity first.** `stats.column_selectivity` estimates the fraction
  of rows surviving each predicate from distinct counts, null fractions, and
  min/max ranges; `combined_selectivity` multiplies per-table predicates.
- **Rules never mutate.** Each rewrite deep-copies the query and returns
  notes, so the original and rewritten SQL can be compared side by side.
- **Baseline comparison.** `Planner.alternative_plans` replans with index
  scans and hash joins disabled, quantifying what the optimizer saved.
- **Fingerprint cache.** Literals are masked before hashing, so
  `WHERE id = 1` and `WHERE id = 2` share one cached plan.
- **Atomic persistence.** JSON state is written to a temp file in the same
  directory and `os.replace`d, so a crash cannot corrupt saved state.

## Extension points

- Add a rewrite: write a function in `optimizer.py` returning
  `(query, notes)` and register it in `optimize_query`.
- Add an operator: extend `parser.py`, `stats.py` (selectivity),
  `executor.py` (semantics), and `validator.py` together.
- Add a physical operator: add a cost formula and a candidate in
  `Planner.plan`.
