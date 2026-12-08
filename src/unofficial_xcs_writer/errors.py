"""Exceptions raised by this library."""

from __future__ import annotations


class XcsError(Exception):
    """Base class for every error this library raises."""


class XcsFormatError(XcsError, ValueError):
    """The input is not a valid `.xcs` or `.xs` file."""


class XcsFontError(XcsError, ValueError):
    """A font file could not be read."""


class XcsBuildError(XcsError, ValueError):
    """A project could not be built from the given data."""


class XcsVariableError(XcsError, ValueError):
    """xTool Studio variables or data rows are invalid or unsupported."""
