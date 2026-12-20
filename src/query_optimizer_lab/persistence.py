"""JSON persistence for catalogs, workloads, config, and reports."""
from __future__ import annotations

import json
import os
import tempfile

from .catalog import Catalog
from .config import OptimizerConfig
from .errors import PersistenceError
from .workload import Workload


def save_json(data, path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True, default=str)
        os.replace(tmp, path)  # atomic on the same filesystem
    except OSError as exc:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise PersistenceError(f"could not save {path}: {exc}") from exc
    return path


def load_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise PersistenceError(f"file not found: {path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise PersistenceError(f"could not load {path}: {exc}") from exc


def save_catalog(catalog, path):
    return save_json(catalog.to_dict(), path)


def load_catalog(path):
    return Catalog.from_dict(load_json(path))


def save_workload(workload, path):
    return save_json(workload.to_dict(), path)


def load_workload(path):
    return Workload.from_dict(load_json(path))


def save_config(config, path):
    return save_json(config.to_dict(), path)


def load_config(path):
    return OptimizerConfig.from_dict(load_json(path))


def save_state(catalog, workload, config, path):
    return save_json(
        {
            "catalog": catalog.to_dict(),
            "workload": workload.to_dict(),
            "config": config.to_dict(),
        },
        path,
    )


def load_state(path):
    data = load_json(path)
    return (
        Catalog.from_dict(data["catalog"]),
        Workload.from_dict(data["workload"]),
        OptimizerConfig.from_dict(data["config"]),
    )
