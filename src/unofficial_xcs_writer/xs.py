"""Read, fill in, and build `.xs` files (xTool Studio 1.7+ workspaces).

An `.xs` file is a ZIP archive of JSON files:

- `.format`: the literal text `v2`.
- `project.json`: project metadata.
- `canvases/<canvasId>.json`: per-canvas metadata (layers, groups, chunk layout).
- `canvases/<canvasId>/displays-<n>.json`: the display objects, as
  `{canvasId, chunkIndex, displays: [...]}`. A canvas may use several chunks.
- `devices/device-<deviceId>.json` and `profiles.json`: processing
  profiles and device bindings.
- `resources/<file>` plus `<file>.meta.json`: binary assets such as the cover.

The TEXT display schema is the same as in `.xcs`. Large PATH displays
may store their `dPath` out of line under `vectors/`; this module never
changes PATH displays, so those stay as they are.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import re
import time
import zipfile
from collections.abc import Iterable, Mapping
from typing import Any

from ._jsutil import encode_json, generate_uuid
from .errors import XcsBuildError, XcsFormatError
from .glyphs import XcsFont
from .substitution import FontSources, collect_text_tokens, substitute_text_displays
from .types import VariableLike, XCSFile, XsProcessingBinding

BytesLike = bytes | bytearray | memoryview

DISPLAYS_CHUNK_RE = re.compile(r"^canvases/[^/]+/displays-\d+\.json$")
_DATA_URL_RE = re.compile(r"^data:([^;]+);base64,(.*)\Z", re.DOTALL)


def _read_entries(data: BytesLike) -> dict[str, tuple[zipfile.ZipInfo, bytes]]:
    """All archive entries, in archive order, keyed by name."""
    try:
        with zipfile.ZipFile(io.BytesIO(bytes(data))) as archive:
            return {info.filename: (info, archive.read(info)) for info in archive.infolist()}
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, EOFError, ValueError) as err:
        raise XcsFormatError(f"Not a valid .xs file: {err}") from err


def _decode_chunk(path: str, data: bytes) -> dict[str, Any]:
    try:
        chunk: Any = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as err:
        raise XcsFormatError(f"Not a valid .xs file: {path} is not valid JSON ({err}).") from err
    if not isinstance(chunk, dict) or not isinstance(chunk.get("displays"), list):
        raise XcsFormatError(f"Not a valid .xs file: {path} has no displays array.")
    return chunk


def _chunk_displays(chunk: dict[str, Any]) -> list[dict[str, Any]]:
    return [display for display in chunk["displays"] if isinstance(display, dict)]


def _check_entries(entries: Mapping[str, tuple[zipfile.ZipInfo, bytes]]) -> None:
    format_entry = entries.get(".format")
    if format_entry is None:
        raise XcsFormatError("Not a valid .xs file: missing .format entry.")
    version = format_entry[1].decode("utf-8", errors="replace").strip()
    if version != "v2":
        raise XcsFormatError(f'Unsupported .xs format version "{version}" (expected "v2").')
    if "project.json" not in entries:
        raise XcsFormatError("Not a valid .xs file: missing project.json.")


def validate_xs_format(data: BytesLike) -> str | None:
    """Checks that `data` is a `.xs` v2 archive.

    Returns:
        `None` when valid, otherwise a message describing the problem.
    """
    try:
        _check_entries(_read_entries(data))
    except XcsFormatError as err:
        return str(err)
    return None


def assert_xs_format(data: BytesLike) -> None:
    """Raises `XcsFormatError` unless `data` is a `.xs` v2 archive with a `project.json`."""
    _check_entries(_read_entries(data))


def extract_xs_tokens(data: BytesLike) -> list[str]:
    """Returns the unique `{{token}}` names in every displays chunk of the archive.

    Raises:
        XcsFormatError: The data is not a valid archive or a chunk is not valid JSON.
    """
    seen: dict[str, None] = {}
    for path, (_, content) in _read_entries(data).items():
        if DISPLAYS_CHUNK_RE.match(path):
            collect_text_tokens(_chunk_displays(_decode_chunk(path, content)), seen)
    return list(seen)


def _write_archive(entries: Iterable[tuple[zipfile.ZipInfo | str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    now = time.localtime()[:6]
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name_or_info, content in entries:
            if isinstance(name_or_info, zipfile.ZipInfo):
                info = zipfile.ZipInfo(name_or_info.filename, name_or_info.date_time)
                info.external_attr = name_or_info.external_attr
            else:
                info = zipfile.ZipInfo(name_or_info, now)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return buffer.getvalue()


def render_xs_file(
    data: BytesLike,
    variables: Iterable[VariableLike],
    values: Mapping[str, str],
    fonts: FontSources | None = None,
) -> bytes:
    """Fills in `{{token}}` placeholders in every displays chunk.

    Behaves like `render_xcs_file`. Returns a new `.xs` archive; every
    entry other than the displays chunks keeps its exact content.

    Raises:
        XcsFormatError: The data is not a valid archive or a chunk is not valid JSON.
        XcsFontError: A supplied font could not be read.
    """
    entries = _read_entries(data)
    font_cache: dict[str, XcsFont] = {}
    variable_list = list(variables)
    output: list[tuple[zipfile.ZipInfo | str, bytes]] = []
    for path, (info, content) in entries.items():
        if DISPLAYS_CHUNK_RE.match(path):
            chunk = _decode_chunk(path, content)
            substitute_text_displays(
                _chunk_displays(chunk), variable_list, values, fonts, font_cache
            )
            content = encode_json(chunk)
        output.append((info, content))
    return _write_archive(output)


def _generate_xs_id(prefix: str) -> str:
    return f"{prefix}:{generate_uuid()}"


def _build_processing(
    canvas_id: str, bindings: Iterable[XsProcessingBinding]
) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    """`profiles.json` contents plus the `LASER_PLANE` mode's `profileRefs` and `bindings`."""
    profiles: dict[str, Any] = {}
    profile_refs: list[str] = []
    device_bindings: list[dict[str, Any]] = []
    for binding in bindings:
        profile_id = _generate_xs_id("profile")
        profiles[profile_id] = {
            "id": profile_id,
            "processingType": binding.processing_type,
            "values": dict(binding.values),
        }
        profile_refs.append(profile_id)
        device_bindings.append(
            {
                "bindingId": _generate_xs_id("binding"),
                "canvasId": canvas_id,
                "mode": "LASER_PLANE",
                "baseProfileId": profile_id,
                "displayIds": list(binding.display_ids),
            }
        )
    return profiles, profile_refs, device_bindings


def _decode_data_url(data_url: str) -> tuple[bytes, str] | None:
    """Decodes `data:<mime>;base64,<data>` into its bytes and mime type."""
    match = _DATA_URL_RE.match(data_url)
    if not match:
        return None
    try:
        return base64.b64decode(match.group(2)), match.group(1)
    except (binascii.Error, ValueError):
        return None


def _cover_entries(cover_data_url: str) -> dict[str, bytes]:
    cover = _decode_data_url(cover_data_url)
    if cover is None:
        return {}
    cover_bytes, mime_type = cover
    return {
        "resources/project-cover.png": cover_bytes,
        "resources/project-cover.png.meta.json": encode_json(
            {
                "ref": "resources/project-cover.png",
                "metadata": {
                    "kind": "image",
                    "source": {"type": "workspace", "value": "project-cover.png"},
                    "mimeType": mime_type,
                },
            }
        ),
    }


def build_xs_archive(
    file: XCSFile,
    processing_bindings: Iterable[XsProcessingBinding] | None = None,
    device_code: str | None = None,
) -> bytes:
    """Packages a generated project (from `XCSGenerator.generate()`) as a `.xs` archive.

    You normally call `XCSGenerator.to_xs_bytes()` instead. Display
    objects carry over unchanged; the container metadata is built fresh.
    `processing_bindings` become `profiles.json` entries and
    `LASER_PLANE` bindings; without them, set power and speed in xTool
    Studio. `device_code` defaults to `file["device"]["id"]`.

    Only one canvas and one displays chunk are written.

    Raises:
        XcsBuildError: The project has no canvas.
    """
    if not file.get("canvas"):
        raise XcsBuildError("Cannot build a .xs archive from a project with no canvas.")
    canvas = file["canvas"][0]
    device_id = file["device"]["id"]
    profiles, profile_refs, device_bindings = _build_processing(
        canvas["id"], processing_bindings or []
    )

    entries: dict[str, bytes] = {
        ".format": b"v2",
        "meta/persistence-meta.json": encode_json(
            {"schemaVersion": "2.0.0", "protocol": "xcs-workspace-v2"}
        ),
        "project.json": encode_json(
            {
                "__v2__": True,
                "version": "2.0.0",
                "schemaMeta": {"schemaVersion": "2.1.0", "format": "directory"},
                "projectId": file["projectTraceID"],
                "projectTraceID": file["projectTraceID"],
                "projectName": "Untitled",
                "activeCanvasId": canvas["id"],
                "activeDeviceId": device_id,
                "versionInfo": {
                    "source": "web",
                    "appVersion": "",
                    "savedAt": file["modify"],
                    "ua": file["ua"],
                    "minRequiredVersion": file["minRequiredVersion"],
                    "appMinRequiredVersion": file["appMinRequiredVersion"],
                    "webMinRequiredVersion": file["webMinRequiredVersion"],
                },
                "created": file["created"],
                "modify": file["modify"],
                "modules": {"canvases": [canvas["id"]], "devices": [device_id]},
                "cover": "resources/project-cover.png",
                "customProjectData": {"projectTraceID": file["projectTraceID"]},
            }
        ),
        "profiles.json": encode_json({"profiles": profiles}),
        f"canvases/{canvas['id']}.json": encode_json(
            {
                "id": canvas["id"],
                "title": canvas["title"],
                "hidden": False,
                "layerData": canvas["layerData"],
                "groupData": canvas["groupData"],
                "extendInfo": {
                    "version": canvas["extendInfo"]["version"],
                    "minCanvasVersion": canvas["extendInfo"]["minCanvasVersion"],
                    "displayProcessConfigMap": {},
                    "rulerPluginData": {"rulerGuide": []},
                    "type": "2d",
                },
                "chunkLayout": {
                    "displayCount": len(canvas["displays"]),
                    "chunkCount": 1,
                    "chunkIndexes": [0],
                },
            }
        ),
        f"canvases/{canvas['id']}/displays-0.json": encode_json(
            {"canvasId": canvas["id"], "chunkIndex": 0, "displays": canvas["displays"]}
        ),
        f"devices/device-{device_id}.json": encode_json(
            {
                "id": device_id,
                "deviceCode": device_code if device_code is not None else device_id,
                "extId": file["extId"],
                "extName": file["extName"],
                "power": [file["device"]["power"]],
                "processing": {
                    canvas["id"]: {
                        "id": canvas["id"],
                        "activeMode": "LASER_PLANE",
                        "modes": {
                            "LASER_PLANE": {
                                "ignoredDisplayIds": [],
                                "data": {
                                    "material": 0,
                                    "thickness": None,
                                    "perimeter": None,
                                    "diameter": None,
                                    "isProcessByLayer": False,
                                    "pathPlanning": "auto",
                                    "fillPlanning": "separate",
                                    "scanDirection": "topToBottom",
                                    "enableOddEvenKerf": True,
                                    "focalLen": None,
                                    "focalLength": None,
                                },
                                "profileRefs": profile_refs,
                                "patches": {},
                                "bindings": device_bindings,
                            }
                        },
                    }
                },
            }
        ),
        **_cover_entries(file["cover"]),
    }
    return _write_archive(entries.items())
