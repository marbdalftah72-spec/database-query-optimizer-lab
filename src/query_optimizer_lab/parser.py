"""A deliberately small, deterministic SQL SELECT parser.

Supported grammar:
  SELECT [DISTINCT] cols FROM table
    [INNER|LEFT|RIGHT JOIN table ON a.col = b.col]...
    [WHERE pred [AND pred]...]
    [GROUP BY cols] [ORDER BY col [ASC|DESC], ...] [LIMIT n]
Predicates: col op literal | col IS [NOT] NULL | col IN (v, ...) |
            col BETWEEN a AND b | col LIKE 'pattern'
"""
from __future__ import annotations

import re

from .errors import ParseError
from .models import JoinClause, Predicate, Query
from .utils import normalize_sql, parse_literal, split_top_level

_IDENT = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?"
_CLAUSES = ("WHERE", "GROUP BY", "ORDER BY", "LIMIT")


def _find_clause(text, keyword, start=0):
    match = re.search(rf"\b{keyword}\b", text[start:], re.IGNORECASE)
    return start + match.start() if match else -1


def parse_predicate(text):
    text = text.strip()
    if text.startswith("(") and text.endswith(")") and " IN " not in text.upper():
        text = text[1:-1].strip()
    m = re.match(rf"^({_IDENT})\s+IS\s+(NOT\s+)?NULL$", text, re.I)
    if m:
        return Predicate(m.group(1), "IS NOT NULL" if m.group(2) else "IS NULL", None, text)
    m = re.match(rf"^({_IDENT})\s+IN\s*\((.*)\)$", text, re.I | re.S)
    if m:
        values = [parse_literal(v) for v in split_top_level(m.group(2))]
        return Predicate(m.group(1), "IN", values, text)
    m = re.match(rf"^({_IDENT})\s+BETWEEN\s+(.+?)\s+AND\s+(.+)$", text, re.I)
    if m:
        return Predicate(
            m.group(1), "BETWEEN",
            (parse_literal(m.group(2)), parse_literal(m.group(3))), text,
        )
    m = re.match(rf"^({_IDENT})\s+(>=|<=|<>|!=|=|>|<|LIKE)\s+(.+)$", text, re.I)
    if m:
        return Predicate(m.group(1), m.group(2).upper(), parse_literal(m.group(3)), text)
    # constant predicate such as 1 = 1 (kept for the constant-folding rule)
    m = re.match(r"^(.+?)\s*(>=|<=|<>|!=|=|>|<)\s*(.+)$", text)
    if m:
        return Predicate(m.group(1).strip(), m.group(2), parse_literal(m.group(3)), text)
    raise ParseError(f"unsupported predicate: {text!r}")


def split_predicates(where):
    """Split on top-level AND, preserving BETWEEN ... AND ..."""
    parts, depth, in_quote, current, i = [], 0, False, [], 0
    upper = where.upper()
    between_pending = False
    while i < len(where):
        ch = where[i]
        if ch == "'":
            in_quote = not in_quote
        if not in_quote:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            if depth == 0 and upper.startswith(" BETWEEN ", i):
                between_pending = True
            if depth == 0 and upper.startswith(" AND ", i):
                if between_pending:
                    between_pending = False
                else:
                    parts.append("".join(current).strip())
                    current = []
                    i += 5
                    continue
        current.append(ch)
        i += 1
    if current:
        parts.append("".join(current).strip())
    return [p for p in parts if p]


def parse_query(sql):
    if not sql or not sql.strip():
        raise ParseError("empty query")
    text = normalize_sql(sql)
    if not re.match(r"(?i)^SELECT\b", text):
        raise ParseError("only SELECT statements are supported")
    from_pos = _find_clause(text, "FROM")
    if from_pos < 0:
        raise ParseError("missing FROM clause")
    select_part = text[len("SELECT"):from_pos].strip()
    distinct = False
    if re.match(r"(?i)^DISTINCT\b", select_part):
        distinct = True
        select_part = select_part[len("DISTINCT"):].strip()
    select_columns = split_top_level(select_part)
    if not select_columns:
        raise ParseError("empty select list")

    rest = text[from_pos + 4:].strip()
    # carve trailing clauses off the FROM/JOIN section
    sections = {}
    positions = []
    for clause in _CLAUSES:
        pos = _find_clause(rest, clause)
        if pos >= 0:
            positions.append((pos, clause))
    positions.sort()
    from_section = rest[: positions[0][0]].strip() if positions else rest
    for idx, (pos, clause) in enumerate(positions):
        end = positions[idx + 1][0] if idx + 1 < len(positions) else len(rest)
        sections[clause] = rest[pos + len(clause):end].strip()

    joins = []
    join_pattern = re.compile(
        rf"(?i)\b(INNER\s+JOIN|LEFT\s+JOIN|RIGHT\s+JOIN|JOIN)\s+({_IDENT})"
        rf"\s+ON\s+({_IDENT})\s*=\s*({_IDENT})"
    )
    first_join = join_pattern.search(from_section)
    base = from_section[: first_join.start()].strip() if first_join else from_section
    base_table = base.split()[0] if base else ""
    if not base_table:
        raise ParseError("missing base table")
    for m in join_pattern.finditer(from_section):
        join_type = m.group(1).upper().replace(" JOIN", "").strip() or "INNER"
        if join_type == "JOIN":
            join_type = "INNER"
        joins.append(JoinClause(m.group(2), m.group(3), m.group(4), join_type))

    predicates = []
    if "WHERE" in sections:
        predicates = [parse_predicate(p) for p in split_predicates(sections["WHERE"])]

    group_by = split_top_level(sections["GROUP BY"]) if "GROUP BY" in sections else []

    order_by = []
    if "ORDER BY" in sections:
        for item in split_top_level(sections["ORDER BY"]):
            bits = item.split()
            descending = len(bits) > 1 and bits[1].upper() == "DESC"
            order_by.append((bits[0], descending))

    limit = None
    if "LIMIT" in sections:
        try:
            limit = int(sections["LIMIT"].split()[0])
        except (ValueError, IndexError):
            raise ParseError(f"invalid LIMIT: {sections['LIMIT']!r}")
        if limit < 0:
            raise ParseError("LIMIT must be non-negative")

    return Query(
        raw=text, select_columns=select_columns, from_table=base_table,
        joins=joins, predicates=predicates, group_by=group_by,
        order_by=order_by, limit=limit, distinct=distinct,
    )


def render_query(query):
    """Render a Query back to SQL (used after rewrite rules)."""
    cols = ", ".join(query.select_columns)
    sql = f"SELECT {'DISTINCT ' if query.distinct else ''}{cols} FROM {query.from_table}"
    for join in query.joins:
        sql += f" {join.join_type} JOIN {join.table} ON {join.left} = {join.right}"
    if query.predicates:
        sql += " WHERE " + " AND ".join(str(p) for p in query.predicates)
    if query.group_by:
        sql += " GROUP BY " + ", ".join(query.group_by)
    if query.order_by:
        sql += " ORDER BY " + ", ".join(
            f"{c} {'DESC' if d else 'ASC'}" for c, d in query.order_by
        )
    if query.limit is not None:
        sql += f" LIMIT {query.limit}"
    return sql
