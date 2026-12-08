"""Real glyph outline extraction for xTool TEXT displays.

This replaces the placeholder squares that a naive generator (or a
TEXT display with an empty `charJSONs`) would show. The on-disk format
was reverse-engineered by diffing generated files against files re-saved
by xTool Studio. Key findings:

- `charJSONs` (not `fontData.glyphData`) is what renders on the canvas:
  one PATH-shaped entry per non-whitespace character.
- Font design units are scaled so 1 em == 25.4 mm (1 inch), whatever
  `style.fontSize` says.
- `fontData.glyphData[char].bbox`, `advanceWidth`, and `leftBearing` use
  the font's Y-up convention. `charJSONs[i].dPath` is Y-down and
  relative to that character's pen/baseline origin (`graphicX`/`graphicY`).
- `charJSONs[i].x/y` is the ink box top-left in canvas coordinates:
  `x = graphicX + bbox.minX`, `y = graphicY - bbox.maxY`.
- A TEXT display's own `x`/`y` equals the first character's box top-left.

Known limitation: only straight, horizontal-baseline layout is
reproduced. xTool Studio's `style.curveX`/`curveY` formula is
undocumented, so substituted text on a curved display is laid out
straight.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

from fontTools.misc.bezierTools import calcCubicBounds, calcQuadraticBounds
from fontTools.pens.basePen import decomposeSuperBezierSegment
from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont

from ._jsutil import format_number, generate_uuid, js_round
from .errors import XcsFontError
from .types import CharJson, FontInfo, GlyphBBox, GlyphData, TextLayoutResult

MM_PER_EM = 25.4

# A path command: ("M", x, y), ("L", x, y), ("Q", x1, y1, x, y),
# ("C", x1, y1, x2, y2, x, y), or ("Z",). Coordinates are font units, Y-up.
PathCommand = tuple[Any, ...]


@dataclass(frozen=True, slots=True)
class Glyph:
    """One glyph's outline and horizontal metrics, in font units."""

    name: str
    advance_width: float
    left_side_bearing: float
    commands: tuple[PathCommand, ...]


class XcsFont:
    """A parsed font (TTF, OTF, WOFF, or WOFF2) ready for glyph extraction.

    Outlines follow the same rules as opentype.js, which the npm version
    of this library uses, so both produce the same paths.
    """

    def __init__(self, tt_font: TTFont) -> None:
        self._tt_font = tt_font
        self._cmap: dict[int, str] = tt_font.getBestCmap() or {}
        self._glyph_order: list[str] = tt_font.getGlyphOrder()
        self._glyph_cache: dict[str, Glyph] = {}

        hhea = tt_font["hhea"]
        os2 = tt_font.get("OS/2")
        self.units_per_em: int = tt_font["head"].unitsPerEm
        self.ascender: float = hhea.ascent
        self.descender: float = hhea.descent
        cap_height = getattr(os2, "sCapHeight", None)
        x_height = getattr(os2, "sxHeight", None)
        self.cap_height: float = (
            cap_height if cap_height is not None else js_round(self.units_per_em * 0.7)
        )
        self.x_height: float = (
            x_height if x_height is not None else js_round(self.units_per_em * 0.5)
        )

    @property
    def tt_font(self) -> TTFont:
        """The underlying fontTools font."""
        return self._tt_font

    def char_to_glyph(self, char: str) -> Glyph:
        """The glyph for one character, or `.notdef` when the font lacks it."""
        glyph_name = self._cmap.get(ord(char), self._glyph_order[0])
        cached = self._glyph_cache.get(glyph_name)
        if cached is None:
            cached = self._load_glyph(glyph_name)
            self._glyph_cache[glyph_name] = cached
        return cached

    def _load_glyph(self, glyph_name: str) -> Glyph:
        advance_width, left_side_bearing = self._tt_font["hmtx"][glyph_name]
        if "glyf" in self._tt_font:
            commands = self._truetype_commands(glyph_name)
        else:
            commands = self._pen_commands(glyph_name)
        return Glyph(glyph_name, advance_width, left_side_bearing, tuple(commands))

    def _truetype_commands(self, glyph_name: str) -> list[PathCommand]:
        """TrueType contours converted the way opentype.js does it.

        Each contour starts at its last on-curve point (or the midpoint
        of two off-curve points), visits every point, and closes with Z.
        """
        glyf = self._tt_font["glyf"]
        coordinates, end_points, flags = glyf[glyph_name].getCoordinates(glyf)
        commands: list[PathCommand] = []
        start = 0
        for end in end_points:
            contour = [
                (coordinates[i][0], coordinates[i][1], bool(flags[i] & 0x01))
                for i in range(start, end + 1)
            ]
            start = end + 1
            if not contour:
                continue
            commands.extend(_contour_commands(contour))
        return commands

    def _pen_commands(self, glyph_name: str) -> list[PathCommand]:
        """CFF (and other non-glyf) outlines via a fontTools pen."""
        pen = RecordingPen()
        self._tt_font.getGlyphSet()[glyph_name].draw(pen)
        commands: list[PathCommand] = []
        current: tuple[float, float] | None = None
        for operator, points in pen.value:
            if operator == "moveTo":
                current = points[0]
                commands.append(("M", *points[0]))
            elif operator == "lineTo":
                current = points[0]
                commands.append(("L", *points[0]))
            elif operator == "curveTo":
                for c1, c2, end in decomposeSuperBezierSegment(points):
                    commands.append(("C", *c1, *c2, *end))
                    current = end
            elif operator == "qCurveTo" and current is not None:
                for control, end in _decompose_quadratic(current, points):
                    commands.append(("Q", *control, *end))
                    current = end
            elif operator == "closePath":
                commands.append(("Z",))
        return commands


def _midpoint(a: tuple[float, float, bool], b: tuple[float, float, bool]) -> tuple[float, float]:
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _contour_commands(contour: list[tuple[float, float, bool]]) -> list[PathCommand]:
    commands: list[PathCommand] = []
    count = len(contour)
    current = contour[-1]
    following = contour[0]
    if current[2]:
        commands.append(("M", current[0], current[1]))
    elif following[2]:
        commands.append(("M", following[0], following[1]))
    else:
        commands.append(("M", *_midpoint(current, following)))

    for index in range(count):
        current = following
        following = contour[(index + 1) % count]
        if current[2]:
            commands.append(("L", current[0], current[1]))
        else:
            end = (following[0], following[1]) if following[2] else _midpoint(current, following)
            commands.append(("Q", current[0], current[1], *end))
    commands.append(("Z",))
    return commands


def _decompose_quadratic(
    start: tuple[float, float], points: tuple[Any, ...]
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Splits a TrueType-style quadratic run into single Q segments."""
    *controls, end = points
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    if end is None:  # closed contour with only off-curve points
        end = start
    for index, control in enumerate(controls):
        if index + 1 < len(controls):
            following = controls[index + 1]
            implied = ((control[0] + following[0]) / 2, (control[1] + following[1]) / 2)
            segments.append((control, implied))
        else:
            segments.append((control, end))
    return segments


def load_font(data: bytes | bytearray | memoryview) -> XcsFont:
    """Loads a font file (TTF, OTF, WOFF, or WOFF2) for glyph extraction.

    WOFF2 needs the `brotli` package (`pip install unofficial-xcs-writer[woff2]`).

    Raises:
        XcsFontError: The data is not a font fontTools can read.
    """
    try:
        return XcsFont(TTFont(io.BytesIO(bytes(data))))
    except Exception as err:  # fontTools raises many different types
        raise XcsFontError(f"Could not read font file: {err}") from err


@cache
def load_default_font() -> XcsFont:
    """The bundled fallback font: Arimo (metric-compatible with Arial, Apache-2.0)."""
    data = resources.files(__package__).joinpath("assets/arimo-regular.woff").read_bytes()
    return load_font(data)


def _scale_for(font: XcsFont) -> float:
    return MM_PER_EM / font.units_per_em


def _font_info_for(font: XcsFont) -> FontInfo:
    scale = _scale_for(font)
    return {
        "unitsPerEm": font.units_per_em,
        "lineHeight": (font.ascender - font.descender) * scale,
        "ascent": font.ascender * scale,
        "descent": font.descender * scale,
        "capHeight": font.cap_height * scale,
        "xHeight": font.x_height * scale,
        "lineGap": 0,
    }


def _path_to_d_string(commands: tuple[PathCommand, ...], scale: float) -> str:
    """SVG path data in mm. Y is negated: xTool paths are Y-down."""

    def point(x: float, y: float) -> str:
        return f"{format_number(x * scale)} {format_number(-y * scale)}"

    parts: list[str] = []
    for command in commands:
        kind = command[0]
        if kind in ("M", "L"):
            parts.append(f"{kind}{point(command[1], command[2])}")
        elif kind == "Q":
            parts.append(f"Q{point(command[1], command[2])} {point(command[3], command[4])}")
        elif kind == "C":
            parts.append(
                f"C{point(command[1], command[2])} {point(command[3], command[4])} "
                f"{point(command[5], command[6])}"
            )
        elif kind == "Z":
            parts.append("Z")
    return "".join(parts)


def _bbox_for(commands: tuple[PathCommand, ...], scale: float) -> GlyphBBox:
    """The exact outline bounding box (curve extrema included), scaled to mm."""
    min_x = min_y = float("inf")
    max_x = max_y = float("-inf")

    def include(x1: float, y1: float, x2: float, y2: float) -> None:
        nonlocal min_x, min_y, max_x, max_y
        min_x, min_y = min(min_x, x1), min(min_y, y1)
        max_x, max_y = max(max_x, x2), max(max_y, y2)

    start = current = (0.0, 0.0)
    for command in commands:
        kind = command[0]
        if kind == "M":
            start = current = (command[1], command[2])
            include(*current, *current)
        elif kind == "L":
            current = (command[1], command[2])
            include(*current, *current)
        elif kind == "Q":
            end = (command[3], command[4])
            include(*calcQuadraticBounds(current, (command[1], command[2]), end))
            current = end
        elif kind == "C":
            end = (command[5], command[6])
            include(
                *calcCubicBounds(current, (command[1], command[2]), (command[3], command[4]), end)
            )
            current = end
        elif kind == "Z":
            current = start

    if min_x == float("inf"):
        return {"minX": 0, "minY": 0, "maxX": 0, "maxY": 0}
    return {
        "minX": min_x * scale,
        "minY": min_y * scale,
        "maxX": max_x * scale,
        "maxY": max_y * scale,
    }


def layout_text(font: XcsFont, text: str, origin_x: float, origin_y: float) -> TextLayoutResult:
    """Builds `glyphData` and `charJSONs` for `text` on a straight baseline.

    The first character's ink box top-left lands at `(origin_x, origin_y)`,
    the same way an xTool TEXT display's own `x`/`y` equals
    `charJSONs[0]`'s `x`/`y`. Units are mm at 1 em = 25.4 mm.
    """
    scale = _scale_for(font)
    font_info = _font_info_for(font)
    glyph_data: dict[str, GlyphData] = {}
    char_jsons: list[CharJson] = []

    graphic_x: float | None = None
    graphic_y = origin_y
    first_box: GlyphBBox | None = None
    min_x = min_y = float("inf")
    max_x = max_y = float("-inf")

    for char in text:
        glyph = font.char_to_glyph(char)
        advance_width = glyph.advance_width * scale

        if char not in glyph_data:
            if not glyph.commands:
                glyph_data[char] = {
                    "dPath": "",
                    "advanceWidth": advance_width,
                    "advanceHeight": font_info["lineHeight"],
                    "leftBearing": 0,
                    "topBearing": 0,
                    "bbox": {"minX": 0, "minY": 0, "maxX": 0, "maxY": 0},
                }
            else:
                bbox = _bbox_for(glyph.commands, scale)
                glyph_data[char] = {
                    "dPath": _path_to_d_string(glyph.commands, scale),
                    "advanceWidth": advance_width,
                    "advanceHeight": font_info["lineHeight"],
                    "leftBearing": glyph.left_side_bearing * scale,
                    "topBearing": font_info["ascent"] - bbox["maxY"],
                    "bbox": bbox,
                }

        data = glyph_data[char]
        has_ink = data["dPath"] != ""

        if graphic_x is None:
            # Anchor the first character (visible or not) at the origin.
            graphic_x = origin_x - data["bbox"]["minX"] if has_ink else origin_x
            if has_ink:
                graphic_y = origin_y + data["bbox"]["maxY"]

        if has_ink:
            x = graphic_x + data["bbox"]["minX"]
            y = graphic_y - data["bbox"]["maxY"]
            width = data["bbox"]["maxX"] - data["bbox"]["minX"]
            height = data["bbox"]["maxY"] - data["bbox"]["minY"]
            char_jsons.append(
                {
                    "id": generate_uuid(),
                    "type": "PATH",
                    "x": x,
                    "y": y,
                    "width": width,
                    "height": height,
                    "offsetX": x,
                    "offsetY": y,
                    "graphicX": graphic_x,
                    "graphicY": graphic_y,
                    "dPath": data["dPath"],
                    "fillRule": "nonzero",
                    "isFill": True,
                }
            )
            if first_box is None:
                first_box = {"minX": x, "minY": y, "maxX": x + width, "maxY": y + height}
            min_x, min_y = min(min_x, x), min(min_y, y)
            max_x, max_y = max(max_x, x + width), max(max_y, y + height)

        graphic_x += advance_width

    has_box = first_box is not None
    return TextLayoutResult(
        font_data={"fontInfo": font_info, "glyphData": glyph_data},
        char_jsons=char_jsons,
        x=first_box["minX"] if first_box else None,
        y=first_box["minY"] if first_box else None,
        width=max_x - min_x if has_box else 0,
        height=max_y - min_y if has_box else 0,
    )
