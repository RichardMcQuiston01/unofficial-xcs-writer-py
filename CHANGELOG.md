# Changelog

[Back to README](./README.md)

| [Unreleased](#unreleased) | [0.1.0 - 2026-12-08](#010---2026-12-08) |

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
