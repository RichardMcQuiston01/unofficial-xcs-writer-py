# unofficial-xcs-writer (Python)

- Author: [Richard McQuiston](mailto:richard.mcquiston01@gmail.com)
- Website: https://richardmcquiston.com/

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/P1V529Z7ZP)

> **Disclaimer:** This is an unofficial, community-built library. It is not affiliated with, endorsed by, or sponsored by xTool or Makeblock.

## Table of Contents

| [Overview](#overview) | [Features](#features) | [Getting Started](#getting-started) | [Supported Machines](#supported-machines) | [Supported Materials](#supported-materials) | [Known Limitations](#known-limitations) | [More Information](#more-information) | [Development](#development) | [Buy Me a Coffee](#buy-me-a-coffee) | [License](#license) | [Copyright](#copyright) |

## Overview

This is a Python library for xTool project files. It reads, builds, and fills in templates for `.xcs` and `.xs` files. It is a port of the npm package [`@richardmcquiston01/unofficial-xcs-writer`](https://www.npmjs.com/package/@richardmcquiston01/unofficial-xcs-writer) (version 0.10.0, plus the X1 support from its next release), and it writes the same output.

An `.xcs` file is plain JSON. An `.xs` file is a ZIP archive of JSON files. xTool Studio 1.7 and newer saves `.xs` by default. It can still open `.xcs` files but can no longer save them.

[Back to Top](#table-of-contents)

## Features

- Find `{{token}}` placeholders in text objects.
- Fill in the placeholders with your own values. The library draws new glyph outlines for the changed text.
- Build a project from scratch. You can add straight, multi-line, or curved text, paths, and images.
- Build projects with more than one canvas.
- Read, create, and fill xTool Studio's own variables (Variable Design) in `.xs` files.
- Save the project as `.xcs` or `.xs`.
- Pick a target machine from a list of 14 xTool devices, including the X1 and its laser modules.
- Pick a material for each canvas in `.xs` output from a list of 11 xTool materials.
- Set power and speed for each object in `.xs` output.

[Back to Top](#table-of-contents)

## Getting Started

### Prerequisites

- Python 3.11 or newer.
- [fontTools](https://github.com/fonttools/fonttools), installed for you as a dependency.

### Installation

```bash
pip install unofficial-xcs-writer
```

To read WOFF2 fonts, install the extra:

```bash
pip install "unofficial-xcs-writer[woff2]"
```

### Usage

To fill in a template, follow these steps:

1. Read the file as `bytes`.
2. Check the format with `validate_xcs_format`. It returns `None` for a valid file, or a message that says what is wrong. (`assert_xcs_format` raises `XcsFormatError` instead.)
3. List the placeholders with `extract_xcs_tokens`.
4. Call `render_xcs_file` with your values.

For `.xs` files, use `validate_xs_format`, `extract_xs_tokens`, and `render_xs_file`. They work the same way.

To build a project, call `create_xcs` with a machine name. Add objects with `.add_text()`, `.add_path()`, and `.add_bitmap()`. Finish with `.to_bytes()` for `.xcs` or `.to_xs_bytes()` for `.xs`.

### Examples

Fill in a template:

```python
from pathlib import Path

from unofficial_xcs_writer import (
    XcsVariable,
    extract_xcs_tokens,
    render_xcs_file,
    validate_xcs_format,
)

data = Path("name-tag.xcs").read_bytes()

error = validate_xcs_format(data)
if error:
    raise SystemExit(error)

tokens = extract_xcs_tokens(data)  # ['FirstName', 'LastName']

variables = [XcsVariable("FirstName", default_value="Guest"), XcsVariable("LastName")]
values = {"FirstName": "Jane", "LastName": "Smith"}

Path("jane.xcs").write_bytes(render_xcs_file(data, variables, values))
```

To use a real font instead of the built-in Arimo, pass the font file bytes by family name:

```python
fonts = {"Arial": Path("arial.ttf").read_bytes()}
render_xcs_file(data, variables, values, fonts)
```

Build a project from scratch:

```python
from pathlib import Path

from unofficial_xcs_writer import (
    Processing,
    create_xcs,
    font_size_points,
    layout_curved_glyph_text,
    layout_glyph_text,
    load_default_font,
)

font = load_default_font()

data = (
    create_xcs("P2S")
    .add_text(
        "Hello", 10, 10,
        font_family="Arial",
        font_size=font_size_points(8),
        layout=layout_glyph_text(font, "Hello", 8, 10, 10),
    )
    .add_text(
        "Arch Text", 0, 40,
        font_family="Arial",
        font_size=font_size_points(6),
        layout=layout_curved_glyph_text(font, "Arch Text", 6, 90, 60, 20, "center"),
    )
    .add_path(
        "M0 0L10 0L10 10L0 10Z", 0, 60, 10, 10,
        processing=Processing("VECTOR_CUTTING", {"power": 80, "speed": 10}),
    )
    .to_xs_bytes()
)
Path("hello.xs").write_bytes(data)
```

A project can have more than one canvas, and `.xs` text can be an xTool Studio variable with its own data rows:

```python
data = (
    create_xcs("P2S")
    .add_text(
        "Millers", 10, 10,
        variable="Last Name",
        layout=layout_glyph_text(font, "Millers", 8, 10, 10),
    )
    .add_variable_row({"Last Name": "McQuiston"})
    .add_variable_row({"Last Name": "Smith"}, repeat=2)
    .add_canvas()
    .add_path("M0 0L10 0L10 10L0 10Z", 0, 0, 10, 10)
    .to_xs_bytes()
)
```

To fill the variables of a file made in xTool Studio, use `set_xs_variable_rows(data, rows)`. xTool Studio lays out each row's text itself, so curved text stays curved.

Keep these points in mind:

- Text needs a glyph `layout`. Without one, xTool Studio shows placeholder blocks instead of real letters.
- The `processing` option only changes `.xs` output. Objects with the same settings share one profile.
- The library does not check the processing values. Confirm power and speed in xTool Studio before you cut.

[Back to Top](#table-of-contents)

## Supported Machines

Pass one of these names to `create_xcs`. The library then uses the real device ids and default power for that machine. Every id below was read from a real xTool Studio export.

| Name | Device code (`.xs`) | `extId` | Default power |
|---|---|---|---|
| P2S | `ZY013` | `P2S` | 55 |
| P3 | `ZY015` | `P3` | 80 |
| S1 | `MD2` | `S1` | 40 |
| M2 | `JS002` | `JS002` | 10 |
| M1 Ultra | `ZH009` | `M1Ultra` | 20 |
| F1 | `MF1` | `F1` | 10 |
| F1 Lite | `GS005` | `GS005` | 10 |
| F1 Ultra | `GS002` | `F1Ultra` | 20 |
| F2 | `GS006` | `GS006` | 5 |
| F2 Ultra | `GS004-CLASS-4` | `GS004-CLASS-4` | 60 |
| F2 Ultra (Single) | `GS007-CLASS-4` | `GS007-CLASS-4` | 60 |
| F2 Ultra UV | `GS009-CLASS-4` | `GS009-CLASS-4` | 5 |
| X1 | `JS001` | `X1` | 55 (all modules: `[55, 20, 30, 5, 60, 0]`) |
| MetalFab | `HJ003` | `HJ003` | 1200 |

xTool Studio's "F2 Ultra MOPA" is the `F2 Ultra` entry.

### X1 laser modules

The X1 keeps one device code whatever module is fitted. The module is set on each processing profile as a `laser` value. Pass `laser_module` to choose it:

| `laser_module` | `laser` value |
|---|---|
| `Fiber 30W` | `30@red` |
| `MOPA 60W` | `60@red` |
| `UV 5W` | `5@uv` |

```python
data = (
    create_xcs("X1", laser_module="MOPA 60W")
    .add_path(
        "M0 0L10 0L10 10L0 10Z", 0, 0, 10, 10,
        processing=Processing("FILL_VECTOR_ENGRAVING", {"power": 20, "speed": 2000}),
    )
    .to_xs_bytes()
)
```

Every profile gets the module's `laser` value unless its `values` already set one. An unknown module raises `XcsBuildError`, and the message lists the valid names.

You can also pass a `MachineProfile` or a plain device id string. A plain string still works, but it gets default values. To export one design for every machine, loop over `XTOOL_MACHINES`.

[Back to Top](#table-of-contents)

## Supported Materials

Call `.set_material(name, thickness=None)` to select the current canvas's material in `.xs` output. Pass one of these names exactly as written. The thickness is in mm and defaults to the value shown.

| Name | Default thickness |
|---|---|
| `1/8"(3mm) Birch Plywood` | 3 |
| `1/8"(3mm) Black Acrylic` | 3 |
| `1/8"(3mm) Clear Transparent Acrylic` | 3 |
| `Black PU Leather` | 1 |
| `Black Silicone` | 2.3 |
| `Blue Denim` | 5 |
| `Clear Soda-Lime Glass` | 4 |
| `Grey Laser Engraving Rubber Sheet` | 2.3 |
| `Red Cardstock-9oz(300g)` | 1 |
| `Silver Anodized Aluminum` | 1 |
| `Square Rock Coaster` | 5 |

```python
create_xcs("P2S").set_material('1/8"(3mm) Birch Plywood').add_path(...).to_xs_bytes()
```

`list(XTOOL_MATERIALS)` gives this list in code. For any other material, pass a `MaterialProfile` with xTool's numeric id.

Choosing a material only labels the canvas. It does not apply xTool's recommended power and speed for that material, so set those with `processing` or in xTool Studio.

[Back to Top](#table-of-contents)

## Known Limitations

- New text on an already curved text object is laid out straight.
- Curved text built from scratch has not been checked against real xTool Studio output.
- Multi-line curved text is not supported.
- `.xcs` output has no processing-profile support.
- xTool Studio variables are `.xs` only, text only, and based on a single sample file.
- Materials are `.xs` only, were all read from P2S files, and do not bring xTool's recommended settings with them.

[Back to Top](#table-of-contents)

## More Information

- [API.md](https://github.com/RichardMcQuiston01/unofficial-xcs-writer-py/blob/main/API.md) lists every function, option, and type.
- [CHANGELOG.md](https://github.com/RichardMcQuiston01/unofficial-xcs-writer-py/blob/main/CHANGELOG.md) lists changes for each release.

[Back to Top](#table-of-contents)

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest              # run the tests
ruff check .        # lint
ruff format .       # format
mypy                # check types
python -m build     # build the sdist and wheel
```

To release, bump `version` in `pyproject.toml` and `__version__` in `src/unofficial_xcs_writer/__init__.py`, then publish a GitHub release tagged `v<version>`. The `Publish to PyPI` workflow tests, builds, and uploads it through PyPI trusted publishing.

`tests/fixtures/js_reference.json` holds output from the npm package for the same inputs. The parity tests check that this library still matches it.

The library uses [fontTools](https://github.com/fonttools/fonttools) to read glyph outlines and the standard `zipfile` module for `.xs` archives. The built-in fallback font is [Arimo](https://fonts.google.com/specimen/Arimo) version 5.2.8, under the Apache 2 license. Its license text is in `third_party/arimo/LICENSE`.

[Back to Top](#table-of-contents)

## Buy Me a Coffee

If this app, code, or repository has helped you or someone you know, please consider donating. I appreciate any help to offset the costs of development and/or AI Credits.

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/P1V529Z7ZP)

[Back to Top](#table-of-contents)

## License

Apache 2. See [LICENSE](https://github.com/RichardMcQuiston01/unofficial-xcs-writer-py/blob/main/LICENSE). The bundled Arimo font also uses the Apache 2 license.

[Back to Top](#table-of-contents)

## Copyright

(c)2026 Richard McQuiston. All rights reserved.

xTool, xTool Studio, and xTool Creative Space are trademarks of Makeblock Co., Ltd. This project is not affiliated with, endorsed by, or sponsored by Makeblock Co., Ltd. or xTool.

[Back to Top](#table-of-contents)
