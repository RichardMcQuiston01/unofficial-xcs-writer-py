from __future__ import annotations

import io

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen

from unofficial_xcs_writer import (
    XcsFont,
    XcsFontError,
    effective_curve_deg,
    layout_curved_glyph_text,
    layout_glyph_text,
    layout_text,
    load_font,
    translate_glyph_layout,
)
from unofficial_xcs_writer._jsutil import format_number, to_json


def build_cff_font() -> bytes:
    """A tiny OTF (CFF outlines) with one square glyph for "A"."""
    builder = FontBuilder(1000, isTTF=False)
    builder.setupGlyphOrder([".notdef", "A", "space"])
    builder.setupCharacterMap({ord("A"): "A", ord(" "): "space"})
    pen = T2CharStringPen(600, None)
    pen.moveTo((100, 0))
    pen.lineTo((500, 0))
    pen.curveTo((500, 300), (400, 700), (100, 700))
    pen.closePath()
    square = pen.getCharString()
    empty = T2CharStringPen(500, None).getCharString()
    builder.setupCFF(
        "Test", {"FullName": "Test"}, {".notdef": empty, "A": square, "space": empty}, {}
    )
    builder.setupHorizontalMetrics({".notdef": (500, 0), "A": (600, 100), "space": (250, 0)})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({"familyName": "Test", "styleName": "Regular"})
    builder.setupOS2(sTypoAscender=800, usWinAscent=800, usWinDescent=200)
    builder.setupPost()
    buffer = io.BytesIO()
    builder.save(buffer)
    return buffer.getvalue()


def test_cff_font_outlines() -> None:
    font = load_font(build_cff_font())
    result = layout_text(font, "A A", 0, 0)
    assert len(result.char_jsons) == 2
    d_path = result.char_jsons[0]["dPath"]
    assert d_path.startswith("M2.54 0L12.70 0C") and d_path.endswith("Z")
    # 1 em = 25.4 mm; the second A is one A advance plus one space later.
    second = result.char_jsons[1]
    assert second["graphicX"] - result.char_jsons[0]["graphicX"] == pytest.approx(
        (600 + 250) * 25.4 / 1000
    )


def test_missing_glyph_uses_notdef(font: XcsFont) -> None:
    assert font.char_to_glyph("✓").name == font.tt_font.getGlyphOrder()[0]


def test_empty_text(font: XcsFont) -> None:
    result = layout_text(font, "  ", 3, 4)
    assert (result.char_jsons, result.x, result.y, result.width, result.height) == (
        [],
        None,
        None,
        0,
        0,
    )
    assert layout_glyph_text(font, "", 8, 0, 0) is None


def test_bad_font() -> None:
    with pytest.raises(XcsFontError, match="Could not read font file"):
        load_font(b"nope")


def test_translate_and_curve_helpers(font: XcsFont) -> None:
    layout = layout_glyph_text(font, "Hi", 10, 0, 0)
    assert layout is not None
    assert translate_glyph_layout(layout, 0, 0) is layout
    moved = translate_glyph_layout(layout, 2, 3)
    assert (moved.x, moved.y) == (2, 3)
    assert moved.char_jsons[0]["x"] == pytest.approx(layout.char_jsons[0]["x"] + 2)
    flat = layout_curved_glyph_text(font, "Hi", 10, 0.5, 40, 10)
    assert flat is not None
    assert (flat.x, flat.y, flat.width, flat.height) == (0, 0, layout.width, layout.height)
    assert [c["dPath"] for c in flat.char_jsons] == [c["dPath"] for c in layout.char_jsons]
    assert effective_curve_deg(None) == 0
    assert effective_curve_deg(400) == 355
    assert effective_curve_deg(-400) == -355


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1.005, "1"), (2.5, "2.50"), (-0.001, "0"), (-1.235, "-1.24"), (12.0, "12"), (0.125, "0.13")],
)
def test_format_number_matches_javascript(value: float, expected: str) -> None:
    assert format_number(value) == expected


def test_to_json_matches_javascript() -> None:
    assert (
        to_json({"a": 1.0, "b": [float("nan"), 2.5], "c": "é"}) == '{"a":1,"b":[null,2.5],"c":"é"}'
    )
