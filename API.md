# API Reference

[Back to README](./README.md)

| [Templates (`.xcs`)](#templates-xcs) | [Templates (`.xs`)](#templates-xs) | [Variables](#variables) | [xTool Studio variables](#xtool-studio-variables) | [Fonts and glyphs](#fonts-and-glyphs) | [Text layout](#text-layout) | [Building](#building) | [Machines](#machines) | [Errors](#errors) | [Naming compared to npm](#naming-compared-to-npm) |

Every function takes file contents as `bytes` (or `bytearray`/`memoryview`) and returns `bytes`.

## Templates (`.xcs`)

| Function | Returns |
|----------|---------|
| `validate_xcs_format(data)` | `None` when `data` is parseable JSON with a `canvas` array, else a message. |
| `assert_xcs_format(data)` | Nothing. Raises `XcsFormatError` when the file is not valid. |
| `read_xcs_file(data)` | The raw JSON text. |
| `extract_xcs_tokens(data)` | Unique token names in every `TEXT` display, without braces, in order found. `{{LastName}}` gives `"LastName"`. |
| `render_xcs_file(data, variables, values, fonts=None)` | The filled-in `.xcs` file. |

`render_xcs_file` replaces placeholders in every `TEXT` display in one pass:

- A token with no entry in `values` uses its variable's `default_value`, or `""`.
- Values are inserted as-is. Inserted text is never scanned for more placeholders.
- Variables with an empty token are ignored. Placeholders with no variable are left alone.

When a display's text changes, the library rebuilds its glyph outlines (`charJSONs` and `fontData`). xTool Studio draws the stored outlines; it does not re-shape text itself. Displays whose text does not change are left untouched.

`fonts` maps a display's `style.fontFamily` to font file bytes (TTF, OTF, WOFF, or WOFF2). Any family not in `fonts` uses the bundled Arimo font, which has the same metrics as Arial.

Only straight layout is reproduced for existing displays. Substituted text on a curved display gets correct letter shapes on a straight line, because xTool's `curveX`/`curveY` formula is undocumented.

[Back to Top](#api-reference)

## Templates (`.xs`)

| Function | Returns |
|----------|---------|
| `validate_xs_format(data)` | `None` when `data` is a ZIP with `.format` equal to `v2` and a `project.json`, else a message. |
| `assert_xs_format(data)` | Nothing. Raises `XcsFormatError` when the file is not valid. |
| `extract_xs_tokens(data)` | Like `extract_xcs_tokens`, across every `canvases/<id>/displays-<n>.json` chunk. |
| `render_xs_file(data, variables, values, fonts=None)` | Like `render_xcs_file`. Returns a new archive; entries other than the displays chunks keep their exact content. |
| `build_xs_archive(file, processing_bindings=None, device_code=None, variables=None, materials=None, device_powers=None)` | A `.xs` archive from `XCSGenerator.generate()` output. You normally call `XCSGenerator.to_xs_bytes()` instead. `materials` is a list of `XsCanvasMaterial(canvas_id, material, thickness=None)`; `device_powers` replaces the device file's `power` array. |

[Back to Top](#api-reference)

## Variables

```python
@dataclass(frozen=True)
class XcsVariable:
    token: str                        # name without braces, e.g. "LastName"
    default_value: str | None = None
```

Plain dicts also work: `{"token": "LastName", "default_value": "Smith"}`. The npm spelling `defaultValue` is accepted too.

`replace_tokens(text, variables, values)` runs the same substitution on a single string.

[Back to Top](#api-reference)

## xTool Studio variables

These are xTool Studio's own variables ("Variable Design"), stored in `.xs` files. They are separate from `{{token}}` placeholders: the file stores a named variable bound to a text object plus data rows, and xTool Studio fills in the text itself at batch time.

| Function | Returns |
|----------|---------|
| `extract_xs_variables(data)` | One `XsCanvasVariableData(canvas_id, variables, rows)` per canvas that has variables, or `[]`. Each variable is an `XsVariableInfo(id, name, type, display_ids)`; each row is an `XsVariableRow(values, repeat)`, with `values` keyed by variable name. |
| `set_xs_variable_rows(data, rows)` | The file with its data rows replaced. |

`set_xs_variable_rows` takes `XsVariableRow` objects or dicts like `{"values": {"Name": "Ann"}, "repeat": 2}`. `repeat` (default 1) is the number of copies. A variable a row leaves out gets its text object's current text. The design itself is not touched, so no glyphs are rebuilt and curved text keeps its curve. Every entry other than the changed `canvases/<id>.json` files keeps its exact content.

It raises `XcsVariableError` when the file has no variables, a row names a variable the file doesn't define, a repeat count is not a positive integer, or a canvas has a non-text variable. The format comes from a single xTool Studio v1.11.9 export, so check the result in xTool Studio.

[Back to Top](#api-reference)

## Fonts and glyphs

| Function | Returns |
|----------|---------|
| `load_font(data)` | An `XcsFont`. Raises `XcsFontError` for data that is not a font. |
| `load_default_font()` | The bundled Arimo font (cached). |
| `layout_text(font, text, origin_x, origin_y)` | A `TextLayoutResult`: glyph data and `charJSONs` at 1 em = 25.4 mm, with the first character's ink box top-left at the origin. |

`XcsFont.char_to_glyph(char)` returns a `Glyph` with `advance_width`, `left_side_bearing`, and path `commands` in font units. `XcsFont.tt_font` is the underlying fontTools `TTFont`.

[Back to Top](#api-reference)

## Text layout

Build the `layout` argument of `add_text()` with one of these. Each returns a `GlyphTextLayout`, or `None` when the text has no ink.

| Function | Layout |
|----------|--------|
| `layout_glyph_text(font, text, em_size_mm, x_mm, y_mm, letter_spacing_mm=0)` | One straight line, with the ink box top-left at `(x_mm, y_mm)`. |
| `layout_multiline_glyph_text(font, text, em_size_mm, letter_spacing_mm, line_height_mult, align)` | `\n`-separated lines, aligned and stacked, anchored at (0, 0). |
| `layout_curved_glyph_text(font, text, em_size_mm, curve_deg, box_width_mm, box_height_mm, align="left", letter_spacing_mm=0)` | One line on an arc spanning `curve_deg` degrees across the box. Positive arches upward; negative bows downward. Not yet checked against real xTool Studio rendering. |

Helpers:

- `translate_glyph_layout(layout, dx_mm, dy_mm)` moves a layout without laying it out again.
- `font_size_points(em_size_mm)` converts mm per em to xTool's `style.fontSize` (points).
- `effective_curve_deg(curve_deg)` gives the curve actually applied: 0 under 1 degree, capped at ±355.

`GlyphTextLayout` has `font_data`, `char_jsons`, and the ink box `x`, `y`, `width`, `height` in mm.

[Back to Top](#api-reference)

## Building

`create_xcs(device_id="P2S", *, device_power=None, canvas_width=None, canvas_height=None, laser_module=None)` or `XCSGenerator(device_id=None, device_power=None, canvas_width=None, canvas_height=None, laser_module=None)` starts a project with one canvas and a default `#00befe` "Cyan" layer. Methods chain:

| Method | Adds |
|--------|------|
| `.add_text(text, x, y, *, font_size, font_family, align, letter_spacing, layer_color, fill_color, line_color, angle, layout, processing, variable)` | A `TEXT` display. Pass `layout` for real glyph outlines. |
| `.add_path(path_data, x, y, width, height, *, layer_color, fill_color, line_color, is_fill, angle, processing)` | A `PATH` display from SVG path data. |
| `.add_bitmap(png_base64, x, y, width_mm, height_mm, origin_width_px, origin_height_px, *, layer_color, angle, processing)` | An embedded PNG, sized in mm. |
| `.add_layer(color, name, order)` | A named, colored layer on the current canvas. |
| `.add_canvas(title=None)` | Another canvas. Every later `add_*` call targets it; the first canvas stays the active one. `title` defaults to `"{panel}<n>"`, which xTool Studio shows as "Canvas n". |
| `.add_variable_row(values, repeat=1)` | A data row for the current canvas's xTool Studio variables. `.xs` only. |
| `.set_material(material, thickness=None)` | The current canvas's material: a `XTOOL_MATERIALS` key or a `MaterialProfile`. `thickness` (mm) defaults to the material's own. Calling it again replaces it. `.xs` only. |

`add_text(..., variable="Name")` makes that text an xTool Studio variable. Add rows with `.add_variable_row({"Name": "value"}, repeat)`; with no rows, one row holding the text's own value is written. Names are unique per canvas. This only affects `.to_xs_bytes()` output.

`processing` is a `Processing(processing_type, values)`, for example `Processing("VECTOR_CUTTING", {"power": 80, "speed": 10})`. It only affects `.to_xs_bytes()` output. With `laser_module` (modular machines such as the X1), every profile also gets that module's `laser` value unless `values` already has one.

Then call `.generate()` (an `XCSFile` dict), `.to_json()` (`str`), `.to_bytes()` (`.xcs` bytes), or `.to_xs_bytes()` (`.xs` bytes).

[Back to Top](#api-reference)

## Machines

`XTOOL_MACHINES` maps a machine name to a `MachineProfile(name, ext_id, ext_name, default_power, device_code=None, powers=None, laser_modules=None)`. `powers` is the full `power` array written to `.xs` output (unless `device_power` overrides it), and `laser_modules` maps a module name to its `laser` value. See the [README](./README.md#supported-machines) for the list.

## Materials

`XTOOL_MATERIALS` maps a material name to a `MaterialProfile(name, id, names, thickness, name_map_thickness=None)`. `id` is xTool's numeric material id, `names` maps a locale code to the display name, and `thickness` is the default in mm. See the [README](./README.md#supported-materials) for the list.

A selected material sets the canvas's `material` and `thickness` in the device file and adds a `customProjectData.materialNameMap` entry. It does not add xTool's recommended settings.

[Back to Top](#api-reference)

## Errors

All errors derive from `XcsError`.

| Error | Raised when |
|-------|-------------|
| `XcsFormatError` | Input is not a valid `.xcs` or `.xs` file, or a displays chunk is not valid JSON. Also a `ValueError`. |
| `XcsFontError` | A font file cannot be read. Also a `ValueError`. |
| `XcsBuildError` | `build_xs_archive` gets a project with no canvas, or a processing binding or material for a canvas that isn't in it. Also raised for an unknown material, a thickness that is not a positive number, or a `laser_module` the machine does not have. Also a `ValueError`. |
| `XcsVariableError` | xTool Studio variables or data rows are invalid or unsupported. Also a `ValueError`. |

[Back to Top](#api-reference)

## Naming compared to npm

Names follow Python style. Function and method names use `snake_case` (`renderXcsFile` is `render_xcs_file`, `.addText()` is `.add_text()`), and options are keyword arguments (`{ fontSize: 24 }` is `font_size=24`). JSON written to project files keeps xTool's own camelCase keys.

| npm | Python |
|-----|--------|
| `ArrayBuffer` input, `Uint8Array` output | `bytes` input and output |
| `layout.charJSONs`, `layout.fontData` | `layout.char_jsons`, `layout.font_data` |
| `{ processingType, values }` | `Processing(processing_type, values)` |
| `toXsBytes()` | `to_xs_bytes()` |
| `addCanvas()`, `addVariableRow()`, `setMaterial()` | `add_canvas()`, `add_variable_row()`, `set_material()` |
| `createXCS(id, { laserModule })` | `create_xcs(id, laser_module=...)` |
| `MaterialProfile.nameMapThickness`, `MachineProfile.laserModules` | `name_map_thickness`, `laser_modules` |
| `extractXsVariables`, `setXsVariableRows` | `extract_xs_variables`, `set_xs_variable_rows` |
| `{ values, repeat }` rows | `XsVariableRow(values, repeat)` or the same dict |
| (none) | `validate_xcs_format`, `validate_xs_format`, `replace_tokens` |

[Back to Top](#api-reference)

---

[Back to README](./README.md)
