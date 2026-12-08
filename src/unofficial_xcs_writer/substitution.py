"""`{{token}}` discovery and substitution shared by `.xcs` and `.xs`."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from .glyphs import XcsFont, layout_text, load_default_font, load_font
from .types import VariableLike, XcsDisplay, XcsVariable

TOKEN_RE = re.compile(r"\{\{([^}]+)\}\}")

FontSources = Mapping[str, bytes | bytearray | memoryview]
"""Font file bytes keyed by a TEXT display's `style.fontFamily`."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def to_variable(variable: VariableLike) -> XcsVariable:
    """Accepts an `XcsVariable` or a dict like `{"token": ..., "default_value": ...}`.

    `defaultValue` (the npm spelling) is accepted too.
    """
    if isinstance(variable, XcsVariable):
        return variable
    default_value = variable.get("default_value", variable.get("defaultValue"))
    return XcsVariable(token=str(variable.get("token") or ""), default_value=default_value)


def collect_text_tokens(displays: Iterable[XcsDisplay], seen: dict[str, None]) -> None:
    """Adds every `{{token}}` name in TEXT displays to `seen` (an ordered set)."""
    for display in displays:
        if display.get("type") == "TEXT" and isinstance(display.get("text"), str):
            for match in TOKEN_RE.finditer(display["text"]):
                seen.setdefault(match.group(1), None)


def replace_tokens(text: str, variables: Iterable[VariableLike], values: Mapping[str, str]) -> str:
    """Replaces `{{token}}` placeholders in one pass.

    Values are inserted literally, and inserted text is never scanned
    for more placeholders. Variables with an empty token are ignored.
    Placeholders with no matching variable are left as they are.
    A missing value falls back to the variable's default, then to `""`.
    """
    replacements: dict[str, str] = {}
    for variable in map(to_variable, variables):
        if not variable.token:
            continue
        value = values.get(variable.token)
        if value is None:
            value = variable.default_value if variable.default_value is not None else ""
        replacements["{{" + variable.token + "}}"] = value
    if not replacements:
        return text

    pattern = re.compile("|".join(re.escape(placeholder) for placeholder in replacements))
    return pattern.sub(lambda match: replacements.get(match.group(), match.group()), text)


def _resolve_font(
    font_family: str | None, fonts: FontSources | None, cache: dict[str, XcsFont]
) -> XcsFont:
    key = font_family or ""
    cached = cache.get(key)
    if cached is not None:
        return cached
    supplied = fonts.get(font_family) if font_family and fonts else None
    font = load_font(supplied) if supplied else load_default_font()
    cache[key] = font
    return font


def substitute_text_displays(
    displays: Iterable[XcsDisplay],
    variables: Iterable[VariableLike],
    values: Mapping[str, str],
    fonts: FontSources | None,
    font_cache: dict[str, XcsFont],
) -> int:
    """Substitutes placeholders in TEXT displays, in place.

    When a display's text changes, its glyph data (`charJSONs` and
    `fontData`) is rebuilt from a real font so xTool Studio draws the
    new text. Fonts come from `fonts` by `style.fontFamily`, falling
    back to the bundled Arimo font. Displays whose text doesn't change
    are left untouched.

    Returns:
        The number of displays whose text changed.

    Raises:
        XcsFontError: A supplied font could not be read.
    """
    variable_list = [to_variable(variable) for variable in variables]
    changed = 0
    for display in displays:
        if display.get("type") != "TEXT" or not isinstance(display.get("text"), str):
            continue

        original_text: str = display["text"]
        text = replace_tokens(original_text, variable_list, values)
        display["text"] = text
        if text == original_text:
            continue
        changed += 1

        style = display.get("style")
        font_family = style.get("fontFamily") if isinstance(style, dict) else None
        font = _resolve_font(
            font_family if isinstance(font_family, str) else None, fonts, font_cache
        )
        origin_x = display["x"] if _is_number(display.get("x")) else 0
        origin_y = display["y"] if _is_number(display.get("y")) else 0

        layout = layout_text(font, text, origin_x, origin_y)
        display["fontData"] = layout.font_data
        display["charJSONs"] = layout.char_jsons
        if layout.x is not None and layout.y is not None:
            display["x"] = layout.x
            display["y"] = layout.y
            display["offsetX"] = layout.x
            display["offsetY"] = layout.y
            display["width"] = layout.width
            display["height"] = layout.height
    return changed
