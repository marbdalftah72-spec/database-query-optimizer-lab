"""Core data models: catalog objects, parsed queries, plans, and advice."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Column:
    name: str
    data_type: str = "text"
    nullable: bool = True
    distinct_count: int = 100
    null_fraction: float = 0.0
    min_value: Any = None
    max_value: Any = None

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


@dataclass
class Index:
    name: str
    table: str
    columns: tuple = ()
    unique: bool = False

    def __post_init__(self):
        self.columns = tuple(self.columns)

    def to_dict(self):
        d = asdict(self)
        d["columns"] = list(self.columns)
        return d

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        data["columns"] = tuple(data.get("columns", ()))
        return cls(**data)


@dataclass
class Table:
    name: str
    columns: list = field(default_factory=list)
    row_count: int = 1000
    page_count: int = 100
    indexes: list = field(default_factory=list)

    def column(self, name):
        short = name.split(".")[-1]
        for col in self.columns:
            if col.name == short:
                return col
        return None

    def has_column(self, name):
        return self.column(name) is not None

    def column_names(self):
        return [c.name for c in self.columns]

    def index_on(self, column):
        short = column.split(".")[-1]
        for idx in self.indexes:
            if idx.columns and idx.columns[0] == short:
                return idx
        return None

    def to_dict(self):
        return {
            "name": self.name,
            "columns": [c.to_dict() for c in self.columns],
            "row_count": self.row_count,
            "page_count": self.page_count,
            "indexes": [i.to_dict() for i in self.indexes],
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            name=data["name"],
            columns=[Column.from_dict(c) for c in data.get("columns", [])],
            row_count=data.get("row_count", 1000),
            page_count=data.get("page_count", 100),
            indexes=[Index.from_dict(i) for i in data.get("indexes", [])],
        )


@dataclass
class Predicate:
    column: str
    operator: str
    value: Any = None
    raw: str = ""

    def to_dict(self):
        return asdict(self)

    def __str__(self):
        if self.raw:
            return self.raw
        return f"{self.column} {self.operator} {self.value!r}"


@dataclass
class JoinClause:
    table: str
    left: str
    right: str
    join_type: str = "INNER"

    def to_dict(self):
        return asdict(self)


@dataclass
class Query:
    raw: str
    select_columns: list = field(default_factory=list)
    from_table: str = ""
    joins: list = field(default_factory=list)
    predicates: list = field(default_factory=list)
    group_by: list = field(default_factory=list)
    order_by: list = field(default_factory=list)  # list of (column, descending)
    limit: int | None = None
    distinct: bool = False

    @property
    def tables(self):
        return [self.from_table] + [j.table for j in self.joins]

    @property
    def is_aggregate(self):
        return bool(self.group_by) or any(
            "(" in c for c in self.select_columns
        )

    def to_dict(self):
        return {
            "raw": self.raw,
            "select_columns": list(self.select_columns),
            "from_table": self.from_table,
            "joins": [j.to_dict() for j in self.joins],
            "predicates": [p.to_dict() for p in self.predicates],
            "group_by": list(self.group_by),
            "order_by": [list(o) for o in self.order_by],
            "limit": self.limit,
            "distinct": self.distinct,
        }


@dataclass
class PlanNode:
    operator: str
    table: str = ""
    estimated_rows: float = 0.0
    cost: float = 0.0
    detail: str = ""
    children: list = field(default_factory=list)

    @property
    def total_cost(self):
        return self.cost + sum(c.total_cost for c in self.children)

    def flatten(self):
        nodes = [self]
        for child in self.children:
            nodes.extend(child.flatten())
        return nodes

    def operators(self):
        return [n.operator for n in self.flatten()]

    def to_dict(self):
        return {
            "operator": self.operator,
            "table": self.table,
            "estimated_rows": self.estimated_rows,
            "cost": round(self.cost, 4),
            "total_cost": round(self.total_cost, 4),
            "detail": self.detail,
            "children": [c.to_dict() for c in self.children],
        }

    def explain(self, indent=0):
        pad = "  " * indent
        label = self.operator
        if self.table:
            label += f" on {self.table}"
        line = (
            f"{pad}{label} rows={self.estimated_rows:.1f} "
            f"cost={self.cost:.2f} total={self.total_cost:.2f}"
        )
        if self.detail:
            line += f" [{self.detail}]"
        lines = [line]
        for child in self.children:
            lines.append(child.explain(indent + 1))
        return "\n".join(lines)


@dataclass
class Recommendation:
    kind: str
    table: str
    columns: tuple = ()
    reason: str = ""
    estimated_benefit: float = 0.0
    ddl: str = ""

    def __post_init__(self):
        self.columns = tuple(self.columns)
        if not self.ddl and self.kind == "create_index" and self.columns:
            cols = "_".join(self.columns)
            self.ddl = (
                f"CREATE INDEX idx_{self.table}_{cols} "
                f"ON {self.table} ({', '.join(self.columns)});"
            )

    def to_dict(self):
        d = asdict(self)
        d["columns"] = list(self.columns)
        return d
