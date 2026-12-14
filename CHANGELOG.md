# Changelog

[Back to README](./README.md)

| [Unreleased](#unreleased) | [0.3.0 - 2026-12-14](#030---2026-12-14) | [0.2.0 - 2026-12-08](#020---2026-12-08) | [0.1.0 - 2026-12-08](#010---2026-12-08) |

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

[Back to Top](#changelog)

## [0.3.0] - 2026-12-14

Brings the library in line with the npm package 0.10.0, plus the X1 support from its next
release.

### Added

- **Materials** (`.xs` only): `XCSGenerator.set_material(material, thickness=None)` selects the
  current canvas's material, from the 11 entries in `XTOOL_MATERIALS` or a `MaterialProfile`.
  It labels the canvas; it does not apply xTool's recommended settings. Adds
  `MaterialProfile` and `XsCanvasMaterial`.
- **xTool X1** in `XTOOL_MACHINES` (device code `JS001`).
- `laser_module` argument on `XCSGenerator` and `create_xcs` for modular machines
  (`"Fiber 30W"`, `"MOPA 60W"` or `"UV 5W"` on the X1). It adds the module's `laser` value
  (`30@red`, `60@red`, `5@uv`) to every processing profile. Unknown modules raise
  `XcsBuildError`.
- `MachineProfile.powers` (the full `power` array written to `.xs`) and
  `MachineProfile.laser_modules`. Both are optional.
- README lists every machine's device code, `extId` and default power, and the materials.
- Parity tests against npm output for materials and the X1.

### Changed

- `build_xs_archive` takes optional `materials` and `device_powers` arguments, and
  `create_xcs` takes optional keyword arguments (`device_power`, `canvas_width`,
  `canvas_height`, `laser_module`). Existing calls behave as before.

[Back to Top](#changelog)

## [0.2.0] - 2026-12-08

Brings the library in line with the npm package 0.9.0.

### Added

- **Multi-canvas projects**: `XCSGenerator.add_canvas(title=None)` starts another canvas; every
  later `add_*` call targets it. `.xcs` and `.xs` output write every canvas. In `.xs` output,
  identical `processing` settings share one profile across canvases, with one binding per canvas.
- **xTool Studio variables** ("Variable Design", `.xs` only):
  - `add_text(..., variable="Name")` and `add_variable_row(values, repeat=1)` create a variable
    and its data rows in generated `.xs` files.
  - `extract_xs_variables(data)` reads variables and rows from an existing `.xs` file.
  - `set_xs_variable_rows(data, rows)` replaces an existing file's data rows; every other
    archive entry keeps its exact content.
  - `XsVariableRow`, `XsVariableInfo`, `XsCanvasVariableData`, `XsCanvasVariables`,
    `XsVariableDefinition`, and `XcsVariableError`.
- Parity tests against npm 0.9.0 output for multi-canvas and variable files.

### Changed

- `build_xs_archive` takes an optional `variables` argument, and `XsProcessingBinding` an
  optional `canvas_id`. Existing calls behave as before.

[Back to Top](#changelog)

## [0.1.0] - 2026-12-08

### Added

- Python port of the npm package `@richardmcquiston01/unofficial-xcs-writer` 0.8.4.
- `.xcs` and `.xs` template support: format checks, token extraction, and substitution with
  glyph outline regeneration.
- Project building with `create_xcs`/`XCSGenerator`: text, paths, bitmaps, layers, and `.xs`
  processing profiles.
- Straight, multi-line, and curved glyph text layout, using fontTools in place of opentype.js.
- Catalog of 13 xTool machines.
- `validate_xcs_format`/`validate_xs_format`, which return an error message instead of raising.
- Parity tests against output recorded from the npm package.

[Back to Top](#changelog)

---

[Back to README](./README.md)
