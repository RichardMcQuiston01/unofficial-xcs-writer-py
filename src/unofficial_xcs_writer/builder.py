"""Build xTool projects from scratch.

A project is one canvas holding TEXT, PATH, and BITMAP display objects,
plus the top-level fields xTool Studio expects. Save it as `.xcs` with
`to_bytes()` or as `.xs` with `to_xs_bytes()`.
"""

from __future__ import annotations

import time
from typing import Self

from ._jsutil import encode_json, generate_uuid, to_json
from .machines import XTOOL_MACHINES, MachineProfile
from .types import (
    Align,
    BitmapDisplayObject,
    Canvas,
    FillStroke,
    FontData,
    GlyphData,
    GlyphTextLayout,
    Layer,
    PathDisplayObject,
    Processing,
    TextDisplayObject,
    XCSFile,
    XsProcessingBinding,
)
from .xs import build_xs_archive

DEFAULT_LAYER_COLOR = "#00befe"
_PREVIEW_PNG = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def _hidden_fill() -> FillStroke:
    return {"paintType": "color", "visible": False, "color": 0, "alpha": 1}


def _stroke(visible: bool) -> FillStroke:
    return {
        "paintType": "color",
        "visible": visible,
        "color": 0,
        "alpha": 1,
        "width": 1,
        "cap": "butt",
        "join": "miter",
        "miterLimit": 4,
        "alignment": 0.5,
    }


class XCSGenerator:
    """Builds a new xTool project with chainable `add_*` methods.

    Args:
        device_id: The target machine. Pass a `XTOOL_MACHINES` key such
            as `"P2S"` or `"F2 Ultra UV"` for its real ids and default
            power, a `MachineProfile` for a machine not in the catalog,
            or any other string to use it as a raw device id.
        device_power: Overrides the machine's default power.
        canvas_width: Canvas width in mm (default 400).
        canvas_height: Canvas height in mm (default 400).
    """

    def __init__(
        self,
        device_id: str | MachineProfile | None = None,
        device_power: float | None = None,
        canvas_width: float | None = None,
        canvas_height: float | None = None,
    ) -> None:
        machine = self._resolve_machine(device_id)
        resolved_id = (
            machine.ext_id if machine else (device_id if isinstance(device_id, str) else "P2S")
        )

        self.device_id: str = resolved_id
        self.ext_name: str = machine.ext_name if machine else resolved_id
        self.device_code: str | None = machine.device_code if machine else None
        self.device_power: float = device_power or (machine.default_power if machine else 0) or 55
        self.canvas_width: float = canvas_width or 400
        self.canvas_height: float = canvas_height or 400

        self._canvas_id = generate_uuid()
        self._canvas = self._create_canvas()
        self._displays: list[TextDisplayObject | PathDisplayObject | BitmapDisplayObject] = []
        self._layers: dict[str, Layer] = {}
        # Keyed by the JSON of (processing_type, values), so displays with
        # identical settings share one profile.
        self._processing_bindings: dict[str, XsProcessingBinding] = {}

        self.add_layer(DEFAULT_LAYER_COLOR, "{Cyan}", 1)

    @staticmethod
    def _resolve_machine(device_id: str | MachineProfile | None) -> MachineProfile | None:
        if isinstance(device_id, MachineProfile):
            return device_id
        return XTOOL_MACHINES.get(device_id if device_id is not None else "P2S")

    def add_text(
        self,
        text: str,
        x: float,
        y: float,
        *,
        font_size: float | None = None,
        font_family: str | None = None,
        align: Align | None = None,
        letter_spacing: float | None = None,
        layer_color: str | None = None,
        fill_color: str | None = None,
        line_color: int | None = None,
        angle: float | None = None,
        layout: GlyphTextLayout | None = None,
        processing: Processing | None = None,
    ) -> Self:
        """Adds a TEXT display.

        Pass `layout` (from `layout_glyph_text`,
        `layout_multiline_glyph_text`, or `layout_curved_glyph_text`) so
        xTool Studio draws real letters. Without it the text renders as
        placeholder blocks, and `x`/`y` are used as given.

        Args:
            font_size: In points (default 72). Use `font_size_points` to
                convert from mm.
            letter_spacing: In points, like `font_size`.
            processing: Laser settings, used only by `.xs` output.
        """
        font_size = font_size or 72
        layer_color = layer_color or DEFAULT_LAYER_COLOR
        font_data = layout.font_data if layout else self._create_simple_font_data(text)
        width = layout.width if layout else len(text) * font_size * 0.6
        height = layout.height if layout else font_size * 0.3
        anchor_x = layout.x if layout else x
        anchor_y = layout.y if layout else y

        display: TextDisplayObject = {
            "id": generate_uuid(),
            "name": None,
            "type": "TEXT",
            "x": anchor_x,
            "y": anchor_y,
            "angle": angle or 0,
            "scale": {"x": 1, "y": 1},
            "skew": {"x": 0, "y": 0},
            "pivot": {"x": 0, "y": 0},
            "localSkew": {"x": 0, "y": 0},
            "offsetX": anchor_x,
            # Real layouts anchor at the ink box top-left, like xTool
            # Studio's own files; placeholder text keeps a baseline offset.
            "offsetY": anchor_y if layout else anchor_y + height,
            "lockRatio": True,
            "isClosePath": True,
            "zOrder": len(self._displays) + 1,
            "groupTag": generate_uuid(),
            "layerTag": layer_color,
            "layerColor": layer_color,
            "visible": True,
            "originColor": "#000000",
            "enableTransform": True,
            "visibleState": True,
            "lockState": False,
            "resourceOrigin": "",
            "customData": {},
            "rootComponentId": "",
            "minCanvasVersion": "0.0.0",
            "fill": _hidden_fill(),
            "stroke": _stroke(visible=True),
            "width": width,
            "height": height,
            "isFill": True,
            "lineColor": line_color or 0xFAA51C,
            "fillColor": fill_color or "#f9932b",
            "text": text,
            "resolution": 1,
            # fontSource "system" avoids xTool's missing-built-in-font
            # warning. curveX/curveY are edit-mode UI state only: xTool
            # Studio renders the stored charJSONs.
            "style": {
                "fontSize": font_size,
                "fontFamily": font_family or "Lato",
                "fontSubfamily": "Regular",
                "fontSource": "system",
                "letterSpacing": letter_spacing or 0,
                "leading": 0,
                "align": align or "center",
                "curveX": 56,
                "curveY": 0,
                "isUppercase": False,
                "isWeld": False,
                "direction": "auto",
                "writingMode": "horizontal-tb",
                "textOrientation": "mixed",
            },
            "fontData": font_data,
            "charJSONs": layout.char_jsons if layout else [],
            "fillRule": "nonzero",
        }
        self._displays.append(display)
        self._register_processing(display["id"], processing)
        return self

    def add_path(
        self,
        path_data: str,
        x: float,
        y: float,
        width: float,
        height: float,
        *,
        layer_color: str | None = None,
        fill_color: str | None = None,
        line_color: int | None = None,
        is_fill: bool = True,
        angle: float | None = None,
        processing: Processing | None = None,
    ) -> Self:
        """Adds a PATH display from SVG path data (in mm)."""
        layer_color = layer_color or DEFAULT_LAYER_COLOR
        display: PathDisplayObject = {
            "id": generate_uuid(),
            "name": None,
            "type": "PATH",
            "x": x,
            "y": y,
            "angle": angle or 0,
            "scale": {"x": 1, "y": 1},
            "skew": {"x": 0, "y": 0},
            "pivot": {"x": 0, "y": 0},
            "localSkew": {"x": 0, "y": 0},
            "offsetX": x,
            "offsetY": y,
            "lockRatio": True,
            "isClosePath": True,
            "zOrder": len(self._displays),
            "groupTag": generate_uuid(),
            "layerTag": layer_color,
            "layerColor": layer_color,
            "visible": True,
            "originColor": "#000000",
            "enableTransform": True,
            "visibleState": True,
            "lockState": False,
            "resourceOrigin": "",
            "customData": {},
            "rootComponentId": "",
            "minCanvasVersion": "0.0.0",
            "fill": _hidden_fill(),
            "stroke": _stroke(visible=True),
            "width": width,
            "height": height,
            "isFill": is_fill,
            "lineColor": line_color or 0xFAA51C,
            "fillColor": fill_color or "#f9932b",
            "points": [],
            "dPath": path_data,
            "fillRule": "nonzero",
            "graphicX": x,
            "graphicY": y,
            "isCompoundPath": False,
        }
        self._displays.append(display)
        self._register_processing(display["id"], processing)
        return self

    def add_bitmap(
        self,
        png_base64: str,
        x: float,
        y: float,
        width_mm: float,
        height_mm: float,
        origin_width_px: int,
        origin_height_px: int,
        *,
        layer_color: str | None = None,
        angle: float | None = None,
        processing: Processing | None = None,
    ) -> Self:
        """Adds an embedded PNG, shown at `width_mm` x `height_mm` with its top-left at (x, y).

        `png_base64` is the PNG file as base64 text, without a `data:` prefix.
        """
        layer_color = layer_color or DEFAULT_LAYER_COLOR
        data_url = f"data:image/png;base64,{png_base64}"
        scale_x = width_mm / origin_width_px if origin_width_px > 0 else 1
        scale_y = height_mm / origin_height_px if origin_height_px > 0 else 1
        display: BitmapDisplayObject = {
            "id": generate_uuid(),
            "name": None,
            "type": "BITMAP",
            "x": x,
            "y": y,
            "angle": angle or 0,
            "scale": {"x": scale_x, "y": scale_y},
            "skew": {"x": 0, "y": 0},
            "pivot": {"x": 0, "y": 0},
            "localSkew": {"x": 0, "y": 0},
            "offsetX": x,
            "offsetY": y,
            "lockRatio": True,
            "isClosePath": False,
            "zOrder": len(self._displays),
            "groupTag": generate_uuid(),
            "layerTag": layer_color,
            "layerColor": layer_color,
            "visible": True,
            "originColor": "#000000",
            "enableTransform": True,
            "visibleState": True,
            "lockState": False,
            "resourceOrigin": "",
            "customData": {},
            "rootComponentId": "",
            "minCanvasVersion": "0.0.0",
            "alpha": 1,
            "fill": _hidden_fill(),
            "stroke": _stroke(visible=False),
            "width": width_mm,
            "height": height_mm,
            "isFill": True,
            "lineColor": 0,
            "fillColor": "#000000",
            "grayValue": [0, 255],
            "sharpness": 50,
            "brightness": 0,
            "contrast": 0,
            "saturation": 0,
            "temperature": 0,
            "tone": 0,
            "colorInverted": False,
            "originWidth": origin_width_px,
            "originHeight": origin_height_px,
            "url": data_url,
            "currentUrl": data_url,
            "dpi": {
                "dpiX": 25.4 / scale_x if scale_x > 0 else 96,
                "dpiY": 25.4 / scale_y if scale_y > 0 else 96,
            },
            "isGray": False,
            "opacity": 1,
        }
        self._displays.append(display)
        self._register_processing(display["id"], processing)
        return self

    def add_layer(self, color: str, name: str, order: int) -> Self:
        """Adds (or replaces) the layer for `color`, e.g. `"#ff0000"`."""
        self._layers[color] = {"name": name, "order": order, "visible": True}
        return self

    def generate(self) -> XCSFile:
        """Returns the complete project as a JSON-ready dict."""
        self._canvas["displays"] = list(self._displays)
        self._canvas["layerData"] = dict(self._layers)
        now = int(time.time() * 1000)
        return {
            "canvasId": self._canvas_id,
            "canvas": [self._canvas],
            "extId": self.device_id,
            "extName": self.ext_name,
            "device": {
                "id": self.device_id,
                "power": self.device_power,
                "data": {"dataType": "Map", "value": []},
                "materialList": [],
                "materialTypeList": [],
                "customProjectData": {},
            },
            "version": "1.1.10",
            "created": now,
            "modify": now,
            "ua": "unofficial-xcs-writer",
            "meta": [],
            "cover": _PREVIEW_PNG,
            "minRequiredVersion": "2.6.0",
            "appMinRequiredVersion": "",
            "webMinRequiredVersion": "",
            "projectTraceID": generate_uuid(),
        }

    def to_json(self) -> str:
        """The project as compact `.xcs` JSON text."""
        return to_json(self.generate())

    def to_bytes(self) -> bytes:
        """The project as a `.xcs` file (UTF-8 JSON). Ignores `processing`."""
        return encode_json(self.generate())

    def to_xs_bytes(self) -> bytes:
        """The project as a `.xs` (v2 workspace) ZIP archive, with processing profiles."""
        return build_xs_archive(
            self.generate(), list(self._processing_bindings.values()), self.device_code
        )

    def _register_processing(self, display_id: str, processing: Processing | None) -> None:
        if processing is None:
            return
        key = to_json([processing.processing_type, dict(processing.values)])
        existing = self._processing_bindings.get(key)
        if existing:
            existing.display_ids.append(display_id)
            return
        self._processing_bindings[key] = XsProcessingBinding(
            processing_type=processing.processing_type,
            values=processing.values,
            display_ids=[display_id],
        )

    def _create_canvas(self) -> Canvas:
        return {
            "id": self._canvas_id,
            "title": "{panel}1",
            "layerData": {},
            "groupData": {},
            "displays": [],
            "extendInfo": {
                "version": "2.15.17",
                "minCanvasVersion": "0.0.0",
                "displayProcessConfigMap": {},
                "rulerPluginData": {"rulerGuide": []},
                "gridOptions": {"color": "normal", "isShow": True},
            },
        }

    @staticmethod
    def _create_simple_font_data(text: str) -> FontData:
        """Placeholder glyphs (squares) used only when no `layout` is given."""
        glyph: GlyphData = {
            "dPath": "M0 0L10 0L10 10L0 10Z",
            "advanceWidth": 15,
            "advanceHeight": 25.4,
            "leftBearing": 0.5,
            "topBearing": 2.2,
            "bbox": {"minX": 0, "minY": 0, "maxX": 15, "maxY": 18.2},
        }
        return {
            "fontInfo": {
                "unitsPerEm": 2000,
                "lineHeight": 30.48,
                "ascent": 25.0698,
                "descent": -5.4102,
                "capHeight": 18.1991,
                "xHeight": 12.8651,
                "lineGap": 0,
            },
            "glyphData": {
                char: {**glyph, "bbox": {**glyph["bbox"]}} for char in dict.fromkeys(text)
            },
        }


def create_xcs(device_id: str | MachineProfile = "P2S") -> XCSGenerator:
    """Starts a new, empty project for `device_id` (see `XCSGenerator`)."""
    return XCSGenerator(device_id=device_id)
