# unofficial-xcs-writer (Python)

- Author: [Richard McQuiston](mailto:richard.mcquiston01@gmail.com)
- Website: https://richardmcquiston.com/

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/P1V529Z7ZP)

> **Disclaimer:** This is an unofficial, community-built library. It is not affiliated with, endorsed by, or sponsored by xTool or Makeblock.

## Table of Contents

| [Overview](#overview) | [Features](#features) | [Getting Started](#getting-started) | [Supported Machines](#supported-machines) | [Known Limitations](#known-limitations) | [More Information](#more-information) | [Development](#development) | [Buy Me a Coffee](#buy-me-a-coffee) | [License](#license) | [Copyright](#copyright) |

## Overview

This is a Python library for xTool project files. It reads, builds, and fills in templates for `.xcs` and `.xs` files. It is a port of the npm package [`@richardmcquiston01/unofficial-xcs-writer`](https://www.npmjs.com/package/@richardmcquiston01/unofficial-xcs-writer) (version 0.9.0), and it writes the same output.

An `.xcs` file is plain JSON. An `.xs` file is a ZIP archive of JSON files. xTool Studio 1.7 and newer saves `.xs` by default. It can still open `.xcs` files but can no longer save them.

[Back to Top](#table-of-contents)

## Features

- Find `{{token}}` placeholders in text objects.
- Fill in the placeholders with your own values. The library draws new glyph outlines for the changed text.
- Build a project from scratch. You can add straight, multi-line, or curved text, paths, and images.
- Build projects with more than one canvas.
- Read, create, and fill xTool Studio's own variables (Variable Design) in `.xs` files.
- Save the project as `.xcs` or `.xs`.
- Pick a target machine from a list of 13 xTool devices.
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

Pass one of these names to `create_xcs`. The library then uses the real device ids and default power for that machine.

| | | | |
|---|---|---|---|
| P2S | P3 | S1 | M2 |
| M1 Ultra | F1 | F1 Lite | F1 Ultra |
| F2 | F2 Ultra | F2 Ultra (Single) | F2 Ultra UV |
| MetalFab | | | |

You can also pass a `MachineProfile` or a plain device id string. A plain string still works, but it gets default values. To export one design for every machine, loop over `XTOOL_MACHINES`.

[Back to Top](#table-of-contents)

## Known Limitations

- New text on an already curved text object is laid out straight.
- Curved text built from scratch has not been checked against real xTool Studio output.
- Multi-line curved text is not supported.
- `.xcs` output has no processing-profile support.
- xTool Studio variables are `.xs` only, text only, and based on a single sample file.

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
