"""In-memory schema catalog with a rich built-in demo schema."""
from __future__ import annotations

from .errors import CatalogError
from .models import Column, Index, Table


class Catalog:
    def __init__(self):
        self.tables = {}

    def add_table(self, table, replace=False):
        if table.name in self.tables and not replace:
            raise CatalogError(f"table already exists: {table.name}")
        if table.row_count < 0 or table.page_count < 0:
            raise CatalogError("row_count/page_count must be non-negative")
        self.tables[table.name] = table
        return table

    def create_table(self, name, columns, row_count=1000, page_count=None):
        cols = [
            c if isinstance(c, Column) else Column(name=c)
            for c in columns
        ]
        if page_count is None:
            page_count = max(1, row_count // 50)
        return self.add_table(
            Table(name=name, columns=cols, row_count=row_count, page_count=page_count)
        )

    def get_table(self, name):
        try:
            return self.tables[name]
        except KeyError:
            raise CatalogError(f"unknown table: {name}")

    def has_table(self, name):
        return name in self.tables

    def drop_table(self, name):
        if name not in self.tables:
            raise CatalogError(f"unknown table: {name}")
        del self.tables[name]

    def add_index(self, index):
        table = self.get_table(index.table)
        for col in index.columns:
            if not table.has_column(col):
                raise CatalogError(f"unknown column {col} on {index.table}")
        if any(i.name == index.name for i in table.indexes):
            raise CatalogError(f"index already exists: {index.name}")
        table.indexes.append(index)
        return index

    def table_names(self):
        return sorted(self.tables)

    def total_rows(self):
        return sum(t.row_count for t in self.tables.values())

    def find_column_owner(self, column, candidates=None):
        short = column.split(".")[-1]
        if "." in column:
            table_name = column.split(".")[0]
            table = self.tables.get(table_name)
            return table_name if table and table.has_column(short) else None
        names = candidates or self.table_names()
        for name in names:
            table = self.tables.get(name)
            if table and table.has_column(short):
                return name
        return None

    def to_dict(self):
        return {"tables": [self.tables[n].to_dict() for n in self.table_names()]}

    @classmethod
    def from_dict(cls, data):
        catalog = cls()
        for table_data in data.get("tables", []):
            catalog.add_table(Table.from_dict(table_data))
        return catalog

    def summary(self):
        return {
            "tables": len(self.tables),
            "total_rows": self.total_rows(),
            "indexes": sum(len(t.indexes) for t in self.tables.values()),
            "columns": sum(len(t.columns) for t in self.tables.values()),
        }


def demo_catalog():
    """E-commerce-flavoured demo schema (no personal data)."""
    catalog = Catalog()
    catalog.add_table(Table(
        name="customers", row_count=50000, page_count=900,
        columns=[
            Column("id", "integer", False, 50000, 0.0, 1, 50000),
            Column("name", "text", False, 48000),
            Column("country", "text", True, 40, 0.02),
            Column("segment", "text", True, 5, 0.0),
            Column("created_at", "date", False, 2000, 0.0, "2020-01-01", "2026-12-01"),
        ],
        indexes=[Index("pk_customers", "customers", ("id",), True)],
    ))
    catalog.add_table(Table(
        name="products", row_count=8000, page_count=160,
        columns=[
            Column("id", "integer", False, 8000, 0.0, 1, 8000),
            Column("sku", "text", False, 8000),
            Column("category", "text", True, 60, 0.01),
            Column("price", "numeric", False, 3000, 0.0, 1, 5000),
            Column("stock", "integer", False, 400, 0.0, 0, 10000),
        ],
        indexes=[
            Index("pk_products", "products", ("id",), True),
            Index("idx_products_sku", "products", ("sku",), True),
        ],
    ))
    catalog.add_table(Table(
        name="orders", row_count=400000, page_count=7000,
        columns=[
            Column("id", "integer", False, 400000, 0.0, 1, 400000),
            Column("customer_id", "integer", False, 50000),
            Column("status", "text", False, 6),
            Column("total", "numeric", False, 50000, 0.0, 1, 20000),
            Column("ordered_at", "date", False, 2500, 0.0, "2021-01-01", "2026-12-01"),
        ],
        indexes=[Index("pk_orders", "orders", ("id",), True)],
    ))
    catalog.add_table(Table(
        name="order_items", row_count=1200000, page_count=18000,
        columns=[
            Column("id", "integer", False, 1200000, 0.0, 1, 1200000),
            Column("order_id", "integer", False, 400000),
            Column("product_id", "integer", False, 8000),
            Column("quantity", "integer", False, 20, 0.0, 1, 50),
            Column("unit_price", "numeric", False, 3000, 0.0, 1, 5000),
        ],
        indexes=[Index("pk_order_items", "order_items", ("id",), True)],
    ))
    catalog.add_table(Table(
        name="payments", row_count=390000, page_count=6000,
        columns=[
            Column("id", "integer", False, 390000, 0.0, 1, 390000),
            Column("order_id", "integer", False, 390000),
            Column("method", "text", False, 4),
            Column("amount", "numeric", False, 50000, 0.0, 1, 20000),
            Column("paid_at", "date", True, 2500, 0.05),
        ],
        indexes=[Index("pk_payments", "payments", ("id",), True)],
    ))
    return catalog


def demo_data():
    """Small in-memory rows matching the demo schema, for execution."""
    return {
        "customers": [
            {"id": 1, "name": "Alpha", "country": "EG", "segment": "retail"},
            {"id": 2, "name": "Beta", "country": "EG", "segment": "wholesale"},
            {"id": 3, "name": "Gamma", "country": "SA", "segment": "retail"},
            {"id": 4, "name": "Delta", "country": "AE", "segment": "retail"},
        ],
        "products": [
            {"id": 10, "sku": "A-1", "category": "tools", "price": 100, "stock": 5},
            {"id": 11, "sku": "B-2", "category": "tools", "price": 250, "stock": 0},
            {"id": 12, "sku": "C-3", "category": "books", "price": 40, "stock": 30},
        ],
        "orders": [
            {"id": 100, "customer_id": 1, "status": "paid", "total": 350},
            {"id": 101, "customer_id": 1, "status": "pending", "total": 40},
            {"id": 102, "customer_id": 3, "status": "paid", "total": 500},
            {"id": 103, "customer_id": 4, "status": "cancelled", "total": 90},
        ],
        "order_items": [
            {"id": 1000, "order_id": 100, "product_id": 10, "quantity": 1, "unit_price": 100},
            {"id": 1001, "order_id": 100, "product_id": 11, "quantity": 1, "unit_price": 250},
            {"id": 1002, "order_id": 102, "product_id": 12, "quantity": 5, "unit_price": 40},
        ],
        "payments": [
            {"id": 500, "order_id": 100, "method": "card", "amount": 350},
            {"id": 501, "order_id": 102, "method": "transfer", "amount": 500},
        ],
    }
