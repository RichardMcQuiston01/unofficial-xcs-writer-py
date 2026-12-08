"""Read and fill in `.xcs` files (a single UTF-8 JSON document)."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

from ._jsutil import encode_json
from .errors import XcsFormatError
from .glyphs import XcsFont
from .substitution import FontSources, collect_text_tokens, substitute_text_displays
from .types import VariableLike, XcsProject

BytesLike = bytes | bytearray | memoryview


def read_xcs_file(data: BytesLike) -> str:
    """Decodes the file and returns the raw JSON text.

    Raises:
        XcsFormatError: The data is not valid UTF-8.
    """
    try:
        return bytes(data).decode("utf-8")
    except UnicodeDecodeError as err:
        raise XcsFormatError(f"Not a valid .xcs file: not UTF-8 text ({err}).") from err


def _parse_project(data: BytesLike) -> XcsProject:
    text = read_xcs_file(data)
    try:
        project: Any = json.loads(text)
    except json.JSONDecodeError as err:
        raise XcsFormatError(f"Not a valid .xcs file: {err}") from err
    if not isinstance(project, dict) or not isinstance(project.get("canvas"), list):
        raise XcsFormatError("Not a valid .xcs file: missing canvas array.")
    return project


def _canvas_displays(project: XcsProject) -> Iterable[list[dict[str, Any]]]:
    for canvas in project["canvas"]:
        displays = canvas.get("displays") if isinstance(canvas, dict) else None
        if isinstance(displays, list):
            yield [display for display in displays if isinstance(display, dict)]


def validate_xcs_format(data: BytesLike) -> str | None:
    """Checks that `data` is a `.xcs` file.

    Returns:
        `None` when valid, otherwise a message describing the problem.
    """
    try:
        _parse_project(data)
    except XcsFormatError as err:
        return str(err)
    return None


def assert_xcs_format(data: BytesLike) -> None:
    """Raises `XcsFormatError` unless `data` is parseable `.xcs` JSON with a `canvas` array."""
    _parse_project(data)


def extract_xcs_tokens(data: BytesLike) -> list[str]:
    """Returns the unique `{{token}}` names (without braces) in all TEXT displays.

    Raises:
        XcsFormatError: The data is not a valid `.xcs` file.
    """
    project = _parse_project(data)
    seen: dict[str, None] = {}
    for displays in _canvas_displays(project):
        collect_text_tokens(displays, seen)
    return list(seen)


def render_xcs_file(
    data: BytesLike,
    variables: Iterable[VariableLike],
    values: Mapping[str, str],
    fonts: FontSources | None = None,
) -> bytes:
    """Fills in `{{token}}` placeholders and returns the new `.xcs` file.

    A token with no entry in `values` uses its variable's default value,
    or `""`. Displays whose text changes get new glyph outlines from
    `fonts` (font file bytes keyed by `style.fontFamily`) or, when the
    family isn't supplied, the bundled Arimo font.

    Raises:
        XcsFormatError: The data is not a valid `.xcs` file.
        XcsFontError: A supplied font could not be read.
    """
    project = _parse_project(data)
    font_cache: dict[str, XcsFont] = {}
    variable_list = list(variables)
    for displays in _canvas_displays(project):
        substitute_text_displays(displays, variable_list, values, fonts, font_cache)
    return encode_json(project)
