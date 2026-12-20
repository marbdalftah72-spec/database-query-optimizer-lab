"""LRU plan cache keyed by query fingerprint."""
from __future__ import annotations

from collections import OrderedDict

from .utils import fingerprint


class PlanCache:
    def __init__(self, capacity=128):
        self.capacity = capacity
        self._store = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, sql):
        key = fingerprint(sql)
        if key in self._store:
            self.hits += 1
            self._store.move_to_end(key)
            return self._store[key]
        self.misses += 1
        return None

    def put(self, sql, value):
        if self.capacity == 0:
            return value
        key = fingerprint(sql)
        self._store[key] = value
        self._store.move_to_end(key)
        while len(self._store) > self.capacity:
            self._store.popitem(last=False)
        return value

    def invalidate(self, sql=None):
        if sql is None:
            self._store.clear()
        else:
            self._store.pop(fingerprint(sql), None)

    def __len__(self):
        return len(self._store)

    def stats(self):
        total = self.hits + self.misses
        return {
            "size": len(self._store),
            "capacity": self.capacity,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hits / total, 4) if total else 0.0,
        }
