"""The Python port must produce the same output as the npm package."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from conftest import assert_matches, strip_ids
from unofficial_xcs_writer import (
    XcsFont,
    extract_xcs_tokens,
    layout_curved_glyph_text,
    layout_glyph_text,
    layout_multiline_glyph_text,
    layout_text,
    render_xcs_file,
)
from unofficial_xcs_writer._jsutil import encode_json


def as_js(result: Any) -> Any:
    """A layout result in the npm package's JSON shape, without ids."""
    if result is None:
        return None
    data = asdict(result)
    data = {
        "fontData": data["font_data"],
        "charJSONs": data["char_jsons"],
        **{key: data[key] for key in ("x", "y", "width", "height")},
    }
    return strip_ids(json.loads(encode_json(data)))


def test_layout_text(font: XcsFont, js_reference: dict[str, Any]) -> None:
    for case in js_reference["layoutText"]:
        assert_matches(as_js(layout_text(font, *case["args"])), case["result"])


def test_layout_glyph_text(font: XcsFont, js_reference: dict[str, Any]) -> None:
    for case in js_reference["layoutGlyphText"]:
        assert_matches(as_js(layout_glyph_text(font, *case["args"])), case["result"])


def test_layout_multiline_glyph_text(font: XcsFont, js_reference: dict[str, Any]) -> None:
    for case in js_reference["multiline"]:
        assert_matches(as_js(layout_multiline_glyph_text(font, *case["args"])), case["result"])


def test_layout_curved_glyph_text(font: XcsFont, js_reference: dict[str, Any]) -> None:
    for case in js_reference["curved"]:
        assert_matches(as_js(layout_curved_glyph_text(font, *case["args"])), case["result"])


def test_render_xcs_file(js_reference: dict[str, Any]) -> None:
    case = js_reference["render"]
    template = json.dumps(case["template"]).encode()
    assert extract_xcs_tokens(template) == case["tokens"]
    output = render_xcs_file(template, case["variables"], case["values"])
    assert_matches(strip_ids(json.loads(output)), case["result"])
