"""Optimizer configuration with validation."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .errors import ValidationError


@dataclass
class OptimizerConfig:
    seq_page_cost: float = 1.0
    random_page_cost: float = 4.0
    cpu_tuple_cost: float = 0.01
    cpu_operator_cost: float = 0.0025
    enable_index_scan: bool = True
    enable_hash_join: bool = True
    enable_nested_loop: bool = True
    enable_sort: bool = True
    work_mem_kb: int = 4096
    max_join_tables: int = 8
    default_selectivity: float = 0.1
    cache_size: int = 128

    def validate(self):
        issues = []
        for name in ("seq_page_cost", "random_page_cost", "cpu_tuple_cost"):
            if getattr(self, name) < 0:
                issues.append(f"{name} must be >= 0")
        if self.work_mem_kb <= 0:
            issues.append("work_mem_kb must be positive")
        if not (0 < self.default_selectivity <= 1):
            issues.append("default_selectivity must be in (0, 1]")
        if self.max_join_tables < 1:
            issues.append("max_join_tables must be >= 1")
        if self.cache_size < 0:
            issues.append("cache_size must be >= 0")
        if issues:
            raise ValidationError("invalid optimizer configuration", issues)
        return True

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        known = {f for f in cls.__dataclass_fields__}
        unknown = set(data) - known
        if unknown:
            raise ValidationError(
                "unknown config keys", [f"unknown key: {k}" for k in sorted(unknown)]
            )
        cfg = cls(**data)
        cfg.validate()
        return cfg
