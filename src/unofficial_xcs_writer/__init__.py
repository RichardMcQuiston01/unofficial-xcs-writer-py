"""Read, write, build, and fill in xTool Creative Space `.xcs` and `.xs` files.

This is an unofficial library. It is not affiliated with, endorsed by,
or sponsored by xTool or Makeblock.
"""

from __future__ import annotations

from .builder import XCSGenerator, create_xcs
from .errors import XcsBuildError, XcsError, XcsFontError, XcsFormatError
from .glyphs import Glyph, XcsFont, layout_text, load_default_font, load_font
from .layout import (
    effective_curve_deg,
    font_size_points,
    layout_curved_glyph_text,
    layout_glyph_text,
    layout_multiline_glyph_text,
    translate_glyph_layout,
)
from .machines import XTOOL_MACHINES, MachineProfile
from .substitution import replace_tokens
from .types import (
    BitmapDisplayObject,
    Canvas,
    CharJson,
    Device,
    DisplayObject,
    ExtendInfo,
    FillStroke,
    FontData,
    FontInfo,
    GlyphBBox,
    GlyphData,
    GlyphTextLayout,
    Layer,
    PathDisplayObject,
    Processing,
    TextDisplayObject,
    TextLayoutResult,
    TextStyle,
    XcsCanvas,
    XcsDisplay,
    XCSFile,
    XcsProject,
    XcsVariable,
    XsDisplaysChunk,
    XsProcessingBinding,
)
from .xcs import (
    assert_xcs_format,
    extract_xcs_tokens,
    read_xcs_file,
    render_xcs_file,
    validate_xcs_format,
)
from .xs import (
    assert_xs_format,
    build_xs_archive,
    extract_xs_tokens,
    render_xs_file,
    validate_xs_format,
)

__version__ = "0.1.0"

__all__ = [
    "XTOOL_MACHINES",
    "BitmapDisplayObject",
    "Canvas",
    "CharJson",
    "Device",
    "DisplayObject",
    "ExtendInfo",
    "FillStroke",
    "FontData",
    "FontInfo",
    "Glyph",
    "GlyphBBox",
    "GlyphData",
    "GlyphTextLayout",
    "Layer",
    "MachineProfile",
    "PathDisplayObject",
    "Processing",
    "TextDisplayObject",
    "TextLayoutResult",
    "TextStyle",
    "XCSFile",
    "XCSGenerator",
    "XcsBuildError",
    "XcsCanvas",
    "XcsDisplay",
    "XcsError",
    "XcsFont",
    "XcsFontError",
    "XcsFormatError",
    "XcsProject",
    "XcsVariable",
    "XsDisplaysChunk",
    "XsProcessingBinding",
    "__version__",
    "assert_xcs_format",
    "assert_xs_format",
    "build_xs_archive",
    "create_xcs",
    "effective_curve_deg",
    "extract_xcs_tokens",
    "extract_xs_tokens",
    "font_size_points",
    "layout_curved_glyph_text",
    "layout_glyph_text",
    "layout_multiline_glyph_text",
    "layout_text",
    "load_default_font",
    "load_font",
    "read_xcs_file",
    "render_xcs_file",
    "render_xs_file",
    "replace_tokens",
    "translate_glyph_layout",
    "validate_xcs_format",
    "validate_xs_format",
]
