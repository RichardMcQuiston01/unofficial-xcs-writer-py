"""Build xTool projects from scratch.

A project is one canvas holding TEXT, PATH, and BITMAP display objects,
plus the top-level fields xTool Studio expects. Save it as `.xcs` with
`to_bytes()` or as `.xs` with `to_xs_bytes()`.
"""

from __future__ import annotations

import math
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Self

from ._jsutil import encode_json, generate_uuid, to_json
from .errors import XcsBuildError, XcsVariableError
from .machines import XTOOL_MACHINES, MachineProfile
from .materials import XTOOL_MATERIALS, MaterialProfile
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
    XsCanvasMaterial,
    XsCanvasVariables,
    XsProcessingBinding,
    XsVariableDefinition,
    XsVariableRow,
)
from .variables import to_variable_row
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


DisplayDict = TextDisplayObject | PathDisplayObject | BitmapDisplayObject


@dataclass(slots=True)
class _CanvasState:
    """One canvas being built, with everything `add_*` calls collect on it."""

    canvas: Canvas
    variables: XsCanvasVariables
    displays: list[DisplayDict] = field(default_factory=list)
    layers: dict[str, Layer] = field(default_factory=dict)
    material: XsCanvasMaterial | None = None


class XCSGenerator:
    """Builds a new xTool project with chainable `add_*` methods.

    The project starts with one canvas. `add_canvas()` starts another;
    every later `add_*` call targets the newest canvas.

    Args:
        device_id: The target machine. Pass a `XTOOL_MACHINES` key such
            as `"P2S"` or `"F2 Ultra UV"` for its real ids and default
            power, a `MachineProfile` for a machine not in the catalog,
            or any other string to use it as a raw device id.
        device_power: Overrides the machine's default power.
        laser_module: For a modular machine (one whose `MachineProfile`
            has `laser_modules`, e.g. `"X1"`), the fitted laser module by
            name, e.g. `"MOPA 60W"`. Every `processing` profile then gets
            that module's `laser` value, unless its `values` already set
            `laser`. Only `.xs` output uses this.
        canvas_width: Canvas width in mm (default 400).
        canvas_height: Canvas height in mm (default 400).

    Raises:
        XcsBuildError: `laser_module` is given for a machine without laser
            modules, or is not one of the machine's modules.
    """

    def __init__(
        self,
        device_id: str | MachineProfile | None = None,
        device_power: float | None = None,
        canvas_width: float | None = None,
        canvas_height: float | None = None,
        laser_module: str | None = None,
    ) -> None:
        machine = self._resolve_machine(device_id)
        resolved_id = (
            machine.ext_id if machine else (device_id if isinstance(device_id, str) else "P2S")
        )

        self.device_id: str = resolved_id
        self.ext_name: str = machine.ext_name if machine else resolved_id
        self.device_code: str | None = machine.device_code if machine else None
        self.device_power: float = device_power or (machine.default_power if machine else 0) or 55
        # The machine's full `power` array, unless `device_power` overrides it.
        self.device_powers: tuple[float, ...] | None = (
            None if device_power else (machine.powers if machine else None)
        )
        # The `laser` value of `laser_module`, added to every processing profile.
        self.laser_value: str | None = self._resolve_laser_module(machine, laser_module)
        self.canvas_width: float = canvas_width or 400
        self.canvas_height: float = canvas_height or 400

        self._canvases: list[_CanvasState] = []
        # Keyed by the JSON of (canvas_id, processing_type, values), so a
        # canvas's displays with identical settings share one binding.
        self._processing_bindings: dict[str, XsProcessingBinding] = {}
        self.add_canvas()

    @property
    def _current(self) -> _CanvasState:
        """The canvas `add_*` calls target: the last one added."""
        return self._canvases[-1]

    def add_canvas(self, title: str | None = None) -> Self:
        """Starts a new canvas; every following `add_*` call targets it.

        The generator starts with one canvas, so call this only for the
        second canvas onwards. Each canvas gets the default cyan layer.
        `title` defaults to `"{panel}<n>"`, which xTool Studio shows as
        "Canvas <n>". The first canvas stays the project's active one.
        """
        canvas_id = generate_uuid()
        canvas_title = title if title is not None else f"{{panel}}{len(self._canvases) + 1}"
        self._canvases.append(
            _CanvasState(
                canvas=self._create_canvas(canvas_id, canvas_title),
                variables=XsCanvasVariables(canvas_id=canvas_id, variables=[], rows=[]),
            )
        )
        self.add_layer(DEFAULT_LAYER_COLOR, "{Cyan}", 1)
        return self

    def add_variable_row(self, values: Mapping[str, str], repeat: int = 1) -> Self:
        """Adds a data row for the current canvas's xTool Studio variables.

        `values` maps a variable name (see `add_text`'s `variable`) to
        this row's text; `repeat` is how many copies to make. A variable
        left out gets its display's own text. With no rows added, one
        row of each display's own text is written. Only `.xs` output
        uses this.

        Raises:
            XcsVariableError: A name is not a variable on the current
                canvas, or `repeat` is not a positive integer.
        """
        known = {variable.name for variable in self._current.variables.variables}
        for name in values:
            if name not in known:
                raise XcsVariableError(
                    f'Cannot add variable row: "{name}" is not a variable on the current '
                    "canvas. Add the text with a `variable` argument first."
                )
        row = to_variable_row(XsVariableRow(dict(values), repeat))
        self._current.variables.rows.append(row)
        return self

    def set_material(self, material: str | MaterialProfile, thickness: float | None = None) -> Self:
        """Selects the current canvas's material.

        `material` is a `XTOOL_MATERIALS` key such as
        `'1/8"(3mm) Birch Plywood'`, or a `MaterialProfile` for a material
        not in the catalog. `thickness` (mm) defaults to the material's
        own. This labels the canvas with the material in xTool Studio; it
        does not apply xTool's recommended power and speed, which still
        come from each display's `processing`. Only `.xs` output uses this.

        Raises:
            XcsBuildError: The material is unknown, or `thickness` is not
                a positive number.
        """
        profile = XTOOL_MATERIALS.get(material) if isinstance(material, str) else material
        if profile is None:
            known = ", ".join(f'"{key}"' for key in XTOOL_MATERIALS)
            raise XcsBuildError(
                f'Unknown material "{material}". Use a key of XTOOL_MATERIALS ({known}) '
                "or pass a MaterialProfile object."
            )
        if thickness is not None and not (
            isinstance(thickness, int | float)
            and not isinstance(thickness, bool)
            and math.isfinite(thickness)
            and thickness > 0
        ):
            raise XcsBuildError(
                f"Material thickness must be a positive number of mm, got {thickness}."
            )
        self._current.material = XsCanvasMaterial(
            canvas_id=self._current.canvas["id"], material=profile, thickness=thickness
        )
        return self

    @staticmethod
    def _resolve_laser_module(
        machine: MachineProfile | None, laser_module: str | None
    ) -> str | None:
        """Maps `laser_module` to its `laser` value, or raises if the machine lacks it."""
        if laser_module is None:
            return None
        modules = machine.laser_modules if machine else None
        if not modules:
            machine_name = machine.name if machine else "unknown"
            raise XcsBuildError(
                f'laser_module "{laser_module}" was given, but machine "{machine_name}" '
                "has no laser modules."
            )
        laser = modules.get(laser_module)
        if laser is None:
            raise XcsBuildError(
                f'Unknown laser_module "{laser_module}" for {machine.name if machine else ""}. '
                f"Expected one of: {', '.join(modules)}."
            )
        return laser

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
        variable: str | None = None,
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
            variable: Makes this text an xTool Studio variable with this
                name, filled by xTool Studio from each data row (see
                `add_variable_row`). Names are unique per canvas. Only
                `.xs` output uses this.

        Raises:
            XcsVariableError: `variable` is empty or already used on this canvas.
        """
        variables = self._current.variables.variables
        if variable is not None:
            if variable == "":
                raise XcsVariableError("Variable name must not be empty.")
            if any(existing.name == variable for existing in variables):
                raise XcsVariableError(
                    f'Variable "{variable}" already exists on the current canvas.'
                )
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
            "zOrder": len(self._current.displays) + 1,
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
        self._current.displays.append(display)
        self._register_processing(display["id"], processing)
        if variable is not None:
            variables.append(XsVariableDefinition(name=variable, display_id=display["id"]))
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
            "zOrder": len(self._current.displays),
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
        self._current.displays.append(display)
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
            "zOrder": len(self._current.displays),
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
        self._current.displays.append(display)
        self._register_processing(display["id"], processing)
        return self

    def add_layer(self, color: str, name: str, order: int) -> Self:
        """Adds (or replaces) the current canvas's layer for `color`, e.g. `"#ff0000"`."""
        self._current.layers[color] = {"name": name, "order": order, "visible": True}
        return self

    def generate(self) -> XCSFile:
        """Returns the complete project as a JSON-ready dict."""
        for state in self._canvases:
            state.canvas["displays"] = list(state.displays)
            state.canvas["layerData"] = dict(state.layers)
        now = int(time.time() * 1000)
        return {
            "canvasId": self._canvases[0].canvas["id"],
            "canvas": [state.canvas for state in self._canvases],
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
        """The project as a `.xs` (v2 workspace) ZIP archive.

        Includes processing profiles, xTool Studio variables and materials.
        """
        return build_xs_archive(
            self.generate(),
            list(self._processing_bindings.values()),
            self.device_code,
            [state.variables for state in self._canvases],
            [state.material for state in self._canvases if state.material is not None],
            self.device_powers,
        )

    def _register_processing(self, display_id: str, processing: Processing | None) -> None:
        if processing is None:
            return
        if self.laser_value is not None and "laser" not in processing.values:
            processing = Processing(
                processing.processing_type, {**processing.values, "laser": self.laser_value}
            )
        canvas_id = self._current.canvas["id"]
        key = to_json([canvas_id, processing.processing_type, dict(processing.values)])
        existing = self._processing_bindings.get(key)
        if existing:
            existing.display_ids.append(display_id)
            return
        self._processing_bindings[key] = XsProcessingBinding(
            processing_type=processing.processing_type,
            values=processing.values,
            display_ids=[display_id],
            canvas_id=canvas_id,
        )

    @staticmethod
    def _create_canvas(canvas_id: str, title: str) -> Canvas:
        return {
            "id": canvas_id,
            "title": title,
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


def create_xcs(
    device_id: str | MachineProfile = "P2S",
    *,
    device_power: float | None = None,
    canvas_width: float | None = None,
    canvas_height: float | None = None,
    laser_module: str | None = None,
) -> XCSGenerator:
    """Starts a new, empty project for `device_id` (see `XCSGenerator`).

    For example, `create_xcs("X1", laser_module="MOPA 60W")`.
    """
    return XCSGenerator(
        device_id=device_id,
        device_power=device_power,
        canvas_width=canvas_width,
        canvas_height=canvas_height,
        laser_module=laser_module,
    )
