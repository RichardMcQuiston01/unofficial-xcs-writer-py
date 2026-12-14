"""Types shared across the library.

JSON structures written into project files are `TypedDict`s, so they
serialize as-is. Values you build and pass around in Python are
dataclasses.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, NotRequired, TypedDict

from .materials import MaterialProfile

Align = Literal["left", "center", "right"]

# Loosely typed views of parsed project files. Real files carry many
# more fields than this library reads, so these stay open dicts.
XcsDisplay = dict[str, Any]
XcsCanvas = dict[str, Any]
XcsProject = dict[str, Any]
XsDisplaysChunk = dict[str, Any]


@dataclass(frozen=True, slots=True)
class XcsVariable:
    """A template variable.

    `token` is the name without braces, e.g. `"LastName"` for
    `{{LastName}}`. `default_value` is used when no value is supplied.
    """

    token: str
    default_value: str | None = None


VariableLike = XcsVariable | Mapping[str, Any]
"""An `XcsVariable`, or a dict with `token` and optional `default_value`/`defaultValue`."""


class GlyphBBox(TypedDict):
    minX: float
    minY: float
    maxX: float
    maxY: float


class GlyphData(TypedDict):
    dPath: str
    advanceWidth: float
    advanceHeight: float
    leftBearing: float
    topBearing: float
    bbox: GlyphBBox


class FontInfo(TypedDict):
    unitsPerEm: int
    lineHeight: float
    ascent: float
    descent: float
    capHeight: float
    xHeight: float
    lineGap: float


class FontData(TypedDict):
    fontInfo: FontInfo
    glyphData: dict[str, GlyphData]


class CharJson(TypedDict):
    id: str
    type: Literal["PATH"]
    x: float
    y: float
    width: float
    height: float
    offsetX: float
    offsetY: float
    graphicX: float
    graphicY: float
    dPath: str
    fillRule: Literal["nonzero"]
    isFill: bool


@dataclass(slots=True)
class TextLayoutResult:
    """Output of `layout_text`.

    `x`/`y` are the new display position (the first character's box
    top-left). They are `None` when the text has no ink.
    """

    font_data: FontData
    char_jsons: list[CharJson]
    x: float | None
    y: float | None
    width: float
    height: float


@dataclass(slots=True)
class GlyphTextLayout:
    """A glyph layout scaled and positioned for one TEXT display.

    `x`, `y`, `width`, and `height` are the ink bounding box in world mm.
    """

    font_data: FontData
    char_jsons: list[CharJson]
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class Processing:
    """Laser settings for one display, e.g. power and speed.

    Only `.xs` output uses these. `processing_type` is an xTool value
    such as `"VECTOR_CUTTING"`, `"VECTOR_ENGRAVING"`, or
    `"FILL_VECTOR_ENGRAVING"`. The library does not check `values`.
    """

    processing_type: str
    values: Mapping[str, Any]


@dataclass(slots=True)
class XsProcessingBinding:
    """A processing profile shared by one or more displays.

    `canvas_id` is the canvas those displays are on. `None` means the
    project's first canvas.
    """

    processing_type: str
    values: Mapping[str, Any]
    display_ids: list[str]
    canvas_id: str | None = None


@dataclass(slots=True)
class XsCanvasMaterial:
    """The material selected on one canvas (`.xs` only, see materials.py).

    `thickness` is in mm; `None` means `material.thickness`.
    """

    canvas_id: str
    material: MaterialProfile
    thickness: float | None = None


# ---------------------------------------------------------------------------
# xTool Studio native variables ("Variable Design", see variables.py)
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class XsVariableRow:
    """One data row: a value per variable name, and how many copies to make."""

    values: dict[str, str]
    repeat: int = 1


XsVariableRowLike = XsVariableRow | Mapping[str, Any]
"""An `XsVariableRow`, or a dict like `{"values": {...}, "repeat": 2}`."""


@dataclass(frozen=True, slots=True)
class XsVariableDefinition:
    """A variable to create on a generated canvas, bound to one TEXT display."""

    name: str
    display_id: str


@dataclass(slots=True)
class XsCanvasVariables:
    """`build_xs_archive`'s variable input for one canvas.

    When `rows` is empty, one row holding each bound display's own text
    is written.
    """

    canvas_id: str
    variables: list[XsVariableDefinition]
    rows: list[XsVariableRow]


@dataclass(slots=True)
class XsVariableInfo:
    """A variable read back from an existing `.xs` file. Only `"TEXT"` types have been seen."""

    id: str
    name: str
    type: str
    display_ids: list[str]


@dataclass(slots=True)
class XsCanvasVariableData:
    """`extract_xs_variables`' result for one canvas."""

    canvas_id: str
    variables: list[XsVariableInfo]
    rows: list[XsVariableRow]


# ---------------------------------------------------------------------------
# Generated project structures (see builder.py)
# ---------------------------------------------------------------------------


class Point(TypedDict):
    x: float
    y: float


class Layer(TypedDict):
    name: str
    order: int
    visible: bool


class FillStroke(TypedDict):
    paintType: str
    visible: bool
    color: int
    alpha: float
    width: NotRequired[float]
    cap: NotRequired[str]
    join: NotRequired[str]
    miterLimit: NotRequired[float]
    alignment: NotRequired[float]


class TextStyle(TypedDict):
    fontSize: float
    fontFamily: str
    fontSubfamily: str
    fontSource: str
    letterSpacing: float
    leading: float
    align: str
    curveX: float
    curveY: float
    isUppercase: bool
    isWeld: bool
    direction: str
    writingMode: str
    textOrientation: str


class DisplayObject(TypedDict):
    id: str
    name: str | None
    type: Literal["TEXT", "PATH", "IMAGE", "BITMAP"]
    x: float
    y: float
    angle: float
    scale: Point
    skew: Point
    pivot: Point
    localSkew: Point
    offsetX: float
    offsetY: float
    lockRatio: bool
    isClosePath: bool
    zOrder: int
    groupTag: str
    layerTag: str
    layerColor: str
    visible: bool
    originColor: str
    enableTransform: bool
    visibleState: bool
    lockState: bool
    resourceOrigin: str
    customData: dict[str, Any]
    rootComponentId: str
    minCanvasVersion: str
    fill: FillStroke
    stroke: FillStroke
    width: float
    height: float
    isFill: bool
    lineColor: int
    fillColor: str
    fillRule: NotRequired[str]


class TextDisplayObject(DisplayObject):
    text: str
    resolution: float
    style: TextStyle
    fontData: FontData
    charJSONs: list[CharJson]


class PathDisplayObject(DisplayObject):
    points: list[Any]
    dPath: str
    graphicX: float
    graphicY: float
    isCompoundPath: bool


class Dpi(TypedDict):
    dpiX: float
    dpiY: float


class BitmapDisplayObject(DisplayObject):
    alpha: float
    grayValue: list[int]
    sharpness: float
    brightness: float
    contrast: float
    saturation: float
    temperature: float
    tone: float
    colorInverted: bool
    originWidth: int
    originHeight: int
    url: str
    currentUrl: str
    dpi: Dpi
    isGray: bool
    opacity: float


class RulerPluginData(TypedDict):
    rulerGuide: list[Any]


class GridOptions(TypedDict):
    color: str
    isShow: bool


class ExtendInfo(TypedDict):
    version: str
    minCanvasVersion: str
    displayProcessConfigMap: dict[str, Any]
    rulerPluginData: RulerPluginData
    gridOptions: GridOptions


class Canvas(TypedDict):
    id: str
    title: str
    layerData: dict[str, Layer]
    groupData: dict[str, Any]
    displays: list[DisplayObject]
    extendInfo: ExtendInfo


class DeviceData(TypedDict):
    dataType: str
    value: list[Any]


class Device(TypedDict):
    id: str
    power: float
    data: DeviceData
    materialList: list[Any]
    materialTypeList: list[Any]
    customProjectData: dict[str, Any]


class XCSFile(TypedDict):
    canvasId: str
    canvas: list[Canvas]
    extId: str
    extName: str
    device: Device
    version: str
    created: int
    modify: int
    ua: str
    meta: list[Any]
    cover: str
    minRequiredVersion: str
    appMinRequiredVersion: str
    webMinRequiredVersion: str
    projectTraceID: str
