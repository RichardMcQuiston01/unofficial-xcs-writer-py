from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from unofficial_xcs_writer import XcsFont, load_default_font

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def font() -> XcsFont:
    return load_default_font()


@pytest.fixture(scope="session")
def js_reference() -> dict[str, Any]:
    """Outputs of the npm package (v0.8.4) for the same inputs."""
    return json.loads((FIXTURES / "js_reference.json").read_text(encoding="utf-8"))


def strip_ids(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: strip_ids(item) for key, item in value.items() if key != "id"}
    if isinstance(value, list):
        return [strip_ids(item) for item in value]
    return value


def assert_matches(actual: Any, expected: Any, path: str = "$") -> None:
    """Deep equality with a tiny tolerance for floats."""
    if isinstance(expected, bool) or isinstance(actual, bool):
        assert actual == expected, path
    elif isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        assert math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9), (
            f"{path}: {actual} != {expected}"
        )
    elif isinstance(expected, dict):
        assert isinstance(actual, dict), path
        assert set(actual) == set(expected), f"{path}: keys {set(actual) ^ set(expected)}"
        for key in expected:
            assert_matches(actual[key], expected[key], f"{path}.{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), path
        for index, (a, e) in enumerate(zip(actual, expected, strict=True)):
            assert_matches(a, e, f"{path}[{index}]")
    else:
        assert actual == expected, f"{path}: {actual!r} != {expected!r}"
