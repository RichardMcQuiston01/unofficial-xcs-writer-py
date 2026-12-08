"""Higher-level text layout built on `layout_text`.

`layout_text` always produces glyphs at a fixed em size (25.4 mm) at the
origin. The functions here rescale and reposition that output: real
font sizes, anchoring, multi-line stacking, and curved (arc) text.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

from ._jsutil import format_number
from .glyphs import XcsFont, layout_text
from .types import Align, CharJson, FontData, GlyphData, GlyphTextLayout

LAYOUT_MM_PER_EM = 25.4
"""`layout_text`'s fixed em size: 72 pt = 1 inch = 25.4 mm."""

MIN_CURVE_DEG = 1.0
"""Curves flatter than this are treated as straight text."""

MAX_CURVE_DEG = 355.0
"""A full circle breaks the chord math, so curves stop just short of it."""

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")
_COMMAND_RE = re.compile(r"([MLQCZ])([^MLQCZ]*)")


def font_size_points(em_size_mm: float) -> float:
    """Converts an em size in mm to xTool's `style.fontSize` unit (points)."""
    return (em_size_mm / LAYOUT_MM_PER_EM) * 72


def _scale_d_path(d_path: str, factor: float) -> str:
    """Multiplies every coordinate in path data by `factor`."""
    return _NUMBER_RE.sub(lambda match: format_number(float(match.group()) * factor), d_path)


@dataclass(frozen=True, slots=True)
class _RotatedPath:
    d_path: str
    min_x: float
    min_y: float
    max_x: float
    max_y: float


def _rotate_d_path(d_path: str, angle_rad: float) -> _RotatedPath:
    """Rotates a glyph path around its local origin (its pen/baseline anchor).

    The returned bounding box covers every coordinate, control points
    included: a small, safe over-estimate of the true ink box.
    """
    cos = math.cos(angle_rad)
    sin = math.sin(angle_rad)
    bounds = [math.inf, math.inf, -math.inf, -math.inf]

    def rotate_command(match: re.Match[str]) -> str:
        command, args = match.group(1), match.group(2)
        if command == "Z":
            return "Z"
        numbers = [float(part) for part in args.split()]
        rotated: list[float] = []
        for index in range(0, len(numbers) - 1, 2):
            x, y = numbers[index], numbers[index + 1]
            rotated_x = x * cos - y * sin
            rotated_y = x * sin + y * cos
            rotated.extend((rotated_x, rotated_y))
            bounds[0] = min(bounds[0], rotated_x)
            bounds[2] = max(bounds[2], rotated_x)
            bounds[1] = min(bounds[1], rotated_y)
            bounds[3] = max(bounds[3], rotated_y)
        return command + " ".join(format_number(value) for value in rotated)

    rotated_path = _COMMAND_RE.sub(rotate_command, d_path)
    if not math.isfinite(bounds[0]):
        return _RotatedPath(rotated_path, 0, 0, 0, 0)
    return _RotatedPath(rotated_path, *bounds)


def _scale_glyph(glyph: GlyphData, factor: float) -> GlyphData:
    bbox = glyph["bbox"]
    return {
        "dPath": _scale_d_path(glyph["dPath"], factor),
        "advanceWidth": glyph["advanceWidth"] * factor,
        "advanceHeight": glyph["advanceHeight"] * factor,
        "leftBearing": glyph["leftBearing"] * factor,
        "topBearing": glyph["topBearing"] * factor,
        "bbox": {
            "minX": bbox["minX"] * factor,
            "minY": bbox["minY"] * factor,
            "maxX": bbox["maxX"] * factor,
            "maxY": bbox["maxY"] * factor,
        },
    }


def layout_glyph_text(
    font: XcsFont,
    text: str,
    em_size_mm: float,
    x_mm: float,
    y_mm: float,
    letter_spacing_mm: float = 0,
) -> GlyphTextLayout | None:
    """Lays out one line of straight text.

    Args:
        font: The font to draw with.
        text: The text. Use `layout_multiline_glyph_text` for `\\n`.
        em_size_mm: Font size as mm per em.
        x_mm: Where the ink box's left edge lands.
        y_mm: Where the ink box's top edge lands.
        letter_spacing_mm: Extra advance added per character position.

    Returns:
        The layout, or `None` when the text has no ink (empty or spaces).
    """
    layout = layout_text(font, text, 0, 0)
    if not layout.char_jsons:
        return None
    factor = em_size_mm / LAYOUT_MM_PER_EM

    # char_jsons holds only inked characters, in order. Walk the text to
    # find each one's character position, so spacing counts spaces too.
    spacing_shifts: list[float] = []
    if letter_spacing_mm > 0:
        for position, char in enumerate(text):
            glyph = layout.font_data["glyphData"].get(char)
            if glyph and glyph["dPath"] != "":
                spacing_shifts.append(position * letter_spacing_mm)

    def spacing_for(index: int) -> float:
        return spacing_shifts[index] if index < len(spacing_shifts) else 0

    # Scale and space at the origin, then shift so the ink box's
    # top-left lands on (x_mm, y_mm).
    placed: list[CharJson] = [
        {
            **char,
            "x": char["x"] * factor + spacing_for(index),
            "y": char["y"] * factor,
            "width": char["width"] * factor,
            "height": char["height"] * factor,
            "offsetX": char["offsetX"] * factor + spacing_for(index),
            "offsetY": char["offsetY"] * factor,
            "graphicX": char["graphicX"] * factor + spacing_for(index),
            "graphicY": char["graphicY"] * factor,
            "dPath": _scale_d_path(char["dPath"], factor),
        }
        for index, char in enumerate(layout.char_jsons)
    ]
    ink_min_x = min(char["x"] for char in placed)
    ink_min_y = min(char["y"] for char in placed)
    ink_max_x = max(char["x"] + char["width"] for char in placed)
    ink_max_y = max(char["y"] + char["height"] for char in placed)
    shift_x = x_mm - ink_min_x
    shift_y = y_mm - ink_min_y

    char_jsons: list[CharJson] = [_shift_char(char, shift_x, shift_y) for char in placed]

    info = layout.font_data["fontInfo"]
    font_data: FontData = {
        "fontInfo": {
            **info,
            "lineHeight": info["lineHeight"] * factor,
            "ascent": info["ascent"] * factor,
            "descent": info["descent"] * factor,
            "capHeight": info["capHeight"] * factor,
            "xHeight": info["xHeight"] * factor,
        },
        "glyphData": {
            char: _scale_glyph(glyph, factor)
            for char, glyph in layout.font_data["glyphData"].items()
        },
    }

    return GlyphTextLayout(
        font_data=font_data,
        char_jsons=char_jsons,
        x=x_mm,
        y=y_mm,
        width=ink_max_x - ink_min_x,
        height=ink_max_y - ink_min_y,
    )


def layout_multiline_glyph_text(
    font: XcsFont,
    text: str,
    em_size_mm: float,
    letter_spacing_mm: float,
    line_height_mult: float,
    align: Align,
) -> GlyphTextLayout | None:
    """Lays out `\\n`-separated lines of straight text.

    Each line is aligned within the block and centered vertically in
    its slot (`em_size_mm * line_height_mult`). The block is anchored at
    (0, 0); its width is the widest line and its height covers every
    slot. Use `translate_glyph_layout` to move it.

    Returns:
        The layout, or `None` when no line has ink.
    """
    lines = text.split("\n")
    if len(lines) == 1:
        return layout_glyph_text(font, text, em_size_mm, 0, 0, letter_spacing_mm)

    slot = em_size_mm * line_height_mult
    layouts = [layout_glyph_text(font, line, em_size_mm, 0, 0, letter_spacing_mm) for line in lines]
    block_width = max([0.0, *(layout.width for layout in layouts if layout)])
    char_jsons: list[CharJson] = []
    glyph_data: dict[str, GlyphData] = {}
    font_info = None

    for index, layout in enumerate(layouts):
        if layout is None:
            continue  # a blank line still takes up its slot
        if align == "center":
            inset_x = (block_width - layout.width) / 2
        elif align == "right":
            inset_x = block_width - layout.width
        else:
            inset_x = 0
        inset_y = index * slot + (slot - layout.height) / 2
        placed = translate_glyph_layout(layout, inset_x, inset_y)
        char_jsons.extend(placed.char_jsons)
        glyph_data.update(placed.font_data["glyphData"])
        font_info = font_info or placed.font_data["fontInfo"]

    if not char_jsons or font_info is None:
        return None
    return GlyphTextLayout(
        font_data={"fontInfo": font_info, "glyphData": glyph_data},
        char_jsons=char_jsons,
        x=0,
        y=0,
        width=block_width,
        height=slot * len(lines),
    )


def _shift_char(char: CharJson, dx_mm: float, dy_mm: float) -> CharJson:
    return {
        **char,
        "x": char["x"] + dx_mm,
        "y": char["y"] + dy_mm,
        "offsetX": char["offsetX"] + dx_mm,
        "offsetY": char["offsetY"] + dy_mm,
        "graphicX": char["graphicX"] + dx_mm,
        "graphicY": char["graphicY"] + dy_mm,
    }


def translate_glyph_layout(layout: GlyphTextLayout, dx_mm: float, dy_mm: float) -> GlyphTextLayout:
    """Returns the same layout moved by `(dx_mm, dy_mm)`, without relaying out."""
    if dx_mm == 0 and dy_mm == 0:
        return layout
    return replace(
        layout,
        x=layout.x + dx_mm,
        y=layout.y + dy_mm,
        char_jsons=[_shift_char(char, dx_mm, dy_mm) for char in layout.char_jsons],
    )


# ---------------------------------------------------------------------------
# Curved text
# ---------------------------------------------------------------------------


def effective_curve_deg(curve_deg: float | None) -> float:
    """The curve actually applied to a textbox; 0 means straight."""
    if curve_deg is None or abs(curve_deg) < MIN_CURVE_DEG:
        return 0
    return max(-MAX_CURVE_DEG, min(MAX_CURVE_DEG, curve_deg))


@dataclass(frozen=True, slots=True)
class _ArcGeometry:
    radius: float
    arc_length: float
    center_x: float
    center_y: float
    start_angle: float
    """Angle (radians) of the arc's start point, from the center."""
    angle_step: float
    """Signed radians of arc angle per mm of arc length."""


def _arc_geometry_for(width_mm: float, height_mm: float, curve_deg: float) -> _ArcGeometry | None:
    """The circular arc a curved textbox's baseline follows.

    Positive curves arch the apex upward (toward smaller y); negative
    curves bow it downward. Returns `None` for straight text.
    """
    degrees = effective_curve_deg(curve_deg)
    if degrees == 0 or width_mm <= 0:
        return None
    theta = (abs(degrees) * math.pi) / 180
    radius = width_mm / (2 * math.sin(theta / 2))
    sagitta = radius * (1 - math.cos(theta / 2))
    up = degrees > 0
    end_y = (height_mm + sagitta) / 2 if up else (height_mm - sagitta) / 2
    center_x = width_mm / 2
    center_y = end_y + radius * math.cos(theta / 2) if up else end_y - radius * math.cos(theta / 2)
    return _ArcGeometry(
        radius=radius,
        arc_length=radius * theta,
        center_x=center_x,
        center_y=center_y,
        start_angle=math.atan2(end_y - center_y, 0 - center_x),
        angle_step=(1 if up else -1) / radius,
    )


def _point_on_arc(arc: _ArcGeometry, distance: float) -> tuple[float, float, float]:
    """The point at arc length `distance` from the start, and the tangent angle there."""
    angle = arc.start_angle + arc.angle_step * distance
    direction = 1 if arc.angle_step > 0 else -1 if arc.angle_step < 0 else 1
    return (
        arc.center_x + arc.radius * math.cos(angle),
        arc.center_y + arc.radius * math.sin(angle),
        math.atan2(math.cos(angle) * direction, -math.sin(angle) * direction),
    )


def layout_curved_glyph_text(
    font: XcsFont,
    text: str,
    em_size_mm: float,
    curve_deg: float,
    box_width_mm: float,
    box_height_mm: float,
    align: Align = "left",
    letter_spacing_mm: float = 0,
) -> GlyphTextLayout | None:
    """Lays out one line of text along a circular arc.

    The arc spans `curve_deg` degrees across a `box_width_mm` wide box.
    Positive values arch upward; negative values bow downward (the same
    convention as SVG `<textPath>` editors). Falls back to straight
    text when the curve is under 1 degree.

    Each character's outline is rotated to the arc's tangent and placed
    on the arc. Its position comes from its share of the straight
    layout's ink width, not true arc-length integration.

    Not yet checked against real xTool Studio rendering: spot-check
    curved output before you rely on it. Multi-line curved text is not
    supported.

    Returns:
        The layout, or `None` when the text has no ink.
    """
    straight = layout_glyph_text(font, text, em_size_mm, 0, 0, letter_spacing_mm)
    if straight is None:
        return None

    arc = _arc_geometry_for(box_width_mm, box_height_mm, curve_deg)
    if arc is None:
        return straight

    if align == "center":
        start_offset = (arc.arc_length - straight.width) / 2
    elif align == "right":
        start_offset = arc.arc_length - straight.width
    else:
        start_offset = 0

    min_x = min_y = math.inf
    max_x = max_y = -math.inf
    char_jsons: list[CharJson] = []
    for char in straight.char_jsons:
        char_center = char["x"] - straight.x + char["width"] / 2
        anchor_x, anchor_y, angle_rad = _point_on_arc(arc, start_offset + char_center)
        rotated = _rotate_d_path(char["dPath"], angle_rad)
        x = anchor_x + rotated.min_x
        y = anchor_y + rotated.min_y
        width = rotated.max_x - rotated.min_x
        height = rotated.max_y - rotated.min_y
        min_x, min_y = min(min_x, x), min(min_y, y)
        max_x, max_y = max(max_x, x + width), max(max_y, y + height)
        char_jsons.append(
            {
                **char,
                "x": x,
                "y": y,
                "width": width,
                "height": height,
                "offsetX": x,
                "offsetY": y,
                "graphicX": anchor_x,
                "graphicY": anchor_y,
                "dPath": rotated.d_path,
            }
        )

    return GlyphTextLayout(
        font_data=straight.font_data,
        char_jsons=char_jsons,
        x=min_x,
        y=min_y,
        width=max_x - min_x,
        height=max_y - min_y,
    )
