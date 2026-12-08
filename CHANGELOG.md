# Changelog

[Back to README](./README.md)

| [Unreleased](#unreleased) | [0.2.0 - 2026-12-08](#020---2026-12-08) | [0.1.0 - 2026-12-08](#010---2026-12-08) |

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
