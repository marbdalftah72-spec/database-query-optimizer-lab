"""Small shared helpers."""
from __future__ import annotations

import hashlib
import json
import re


def normalize_sql(sql):
    return re.sub(r"\s+", " ", sql.strip().rstrip(";")).strip()


def fingerprint(sql):
    """Stable fingerprint: literals replaced, case/space normalized."""
    text = normalize_sql(sql).lower()
    text = re.sub(r"'[^']*'", "?", text)
    text = re.sub(r"\b\d+(\.\d+)?\b", "?", text)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def short_column(name):
    return name.split(".")[-1].strip()


def table_of(name, default=""):
    parts = name.split(".")
    return parts[0] if len(parts) > 1 else default


def parse_literal(token):
    token = token.strip()
    if len(token) >= 2 and token[0] == "'" and token[-1] == "'":
        return token[1:-1].replace("''", "'")
    if token.lower() in ("true", "false"):
        return token.lower() == "true"
    if token.lower() == "null":
        return None
    try:
        return int(token)
    except ValueError:
        pass
    try:
        return float(token)
    except ValueError:
        return token


def clamp(value, low, high):
    return max(low, min(high, value))


def format_number(value):
    if isinstance(value, float):
        return f"{value:,.2f}"
    return f"{value:,}"


def canonical_json(data):
    return json.dumps(data, indent=2, sort_keys=True, default=str)


def split_top_level(text, separator=","):
    parts, depth, current, in_quote = [], 0, [], False
    for ch in text:
        if ch == "'":
            in_quote = not in_quote
        if not in_quote:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == separator and depth == 0:
                parts.append("".join(current).strip())
                current = []
                continue
        current.append(ch)
    if current:
        parts.append("".join(current).strip())
    return [p for p in parts if p]
