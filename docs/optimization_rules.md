# Optimization rules

Logical rewrites run in `optimizer.optimize_query`, in this order. Each rule
is a pure function returning the new query plus human-readable notes.

1. **Constant folding** — `WHERE 1 = 1 AND status = 'paid'` drops the
   always-true predicate; an always-false predicate is kept and flagged so
   the empty result is explicit.
2. **Predicate pushdown** — predicates are ordered equality-first and each
   is annotated with the table scan it can be pushed into, so filtering
   happens before joins.
3. **Projection pruning** — `SELECT *` expands to explicit columns and
   duplicate select columns are removed.
4. **Join reordering** — with three or more tables, joins are ordered by
   ascending table size so intermediate results stay small.
5. **Redundant sort elimination** — duplicate ORDER BY keys are removed and
   an ORDER BY matching the GROUP BY prefix is flagged as reusable.
6. **Limit pushdown** — `ORDER BY ... LIMIT n` becomes a top-n heap sort;
   bare `LIMIT n` stops the scan early.

## Physical choices (planner)

- **Scan**: index scan when a usable index exists *and* its estimated cost
  beats the sequential scan; otherwise a sequential scan. Point lookups on
  primary keys therefore use the index, while `status = 'paid'` (one of six
  values over 400k rows) correctly stays sequential.
- **Join**: hash join vs nested loop by estimated cost; hash joins spill
  (cost multiplier) when the build side exceeds `work_mem_kb`.
- **Aggregate / Sort / Limit** nodes wrap the join tree with their own
  row estimates and costs.

## Index advice

The advisor recommends composite indexes (equality columns first, up to
three) for filtered or joined columns on tables with at least 1,000 rows
that lack a leading-column index, plus sort-column indexes. Workload advice
weights recommendations by execution frequency and merges duplicates;
`unused_indexes` flags non-unique indexes no workload query touches.
