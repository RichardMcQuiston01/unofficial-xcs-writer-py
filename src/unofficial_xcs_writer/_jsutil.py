"""Helpers that reproduce JavaScript number and JSON behavior.

The npm package this library ports writes numbers with JavaScript's
`Math.round`, `toFixed`, and `JSON.stringify`. These helpers give the
same output, so files from both libraries match.
"""

from __future__ import annotations

import json
import math
import uuid
from typing import Any


def js_round(value: float) -> int:
    """JavaScript `Math.round`: halves round toward positive infinity."""
    return math.floor(value + 0.5)


def format_number(value: float) -> str:
    """Rounds to 2 decimals and drops trailing zeros for whole numbers.

    Matches the npm package's `formatNumber`/`fmt` helpers:
    `Math.round(n * 100) / 100`, then `String(n)` for integers or
    `n.toFixed(2)` otherwise.
    """
    rounded = js_round(value * 100) / 100
    if rounded.is_integer():
        return str(int(rounded))
    return f"{rounded:.2f}"


def normalize_for_json(value: Any) -> Any:
    """Converts values so `json.dumps` writes what `JSON.stringify` would.

    Whole floats become ints (`10.0` -> `10`), and NaN/Infinity become
    `None` (`null`). Dicts and lists are copied; other values pass
    through unchanged.
    """
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        if value.is_integer() and abs(value) < 1e21:
            return int(value)
        return value
    if isinstance(value, dict):
        return {key: normalize_for_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalize_for_json(item) for item in value]
    return value


def to_json(value: Any) -> str:
    """Compact JSON, like `JSON.stringify(value)`."""
    return json.dumps(
        normalize_for_json(value), ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def encode_json(value: Any) -> bytes:
    """`to_json` encoded as UTF-8.

    Text with lone surrogates (possible after parsing JSON that escapes
    them) can't be encoded as UTF-8, so it falls back to ASCII-escaped
    JSON, which is still valid.
    """
    text = to_json(value)
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:
        return json.dumps(
            normalize_for_json(value), ensure_ascii=True, separators=(",", ":"), allow_nan=False
        ).encode("ascii")


def generate_uuid() -> str:
    """A random v4 UUID string, like `crypto.randomUUID()`."""
    return str(uuid.uuid4())
