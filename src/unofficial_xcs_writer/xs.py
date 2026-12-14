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
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from ._jsutil import encode_json, generate_uuid, to_json
from .errors import XcsBuildError, XcsFormatError, XcsVariableError
from .glyphs import XcsFont
from .substitution import FontSources, collect_text_tokens, substitute_text_displays
from .types import (
    VariableLike,
    XcsDisplay,
    XCSFile,
    XsCanvasMaterial,
    XsCanvasVariableData,
    XsCanvasVariables,
    XsProcessingBinding,
    XsVariableRowLike,
)
from .variables import (
    BatchData,
    build_canvas_variables,
    empty_batch_data,
    read_batch_data,
    replace_batch_rows,
    to_variable_row,
)

BytesLike = bytes | bytearray | memoryview

DISPLAYS_CHUNK_RE = re.compile(r"^canvases/[^/]+/displays-\d+\.json$")
CANVAS_META_RE = re.compile(r"^canvases/([^/]+)\.json$")
_DATA_URL_RE = re.compile(r"^data:([^;]+);base64,(.*)\Z", re.DOTALL)


def _read_entries(data: BytesLike) -> dict[str, tuple[zipfile.ZipInfo, bytes]]:
    """All archive entries, in archive order, keyed by name."""
    try:
        with zipfile.ZipFile(io.BytesIO(bytes(data))) as archive:
            return {info.filename: (info, archive.read(info)) for info in archive.infolist()}
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, EOFError, ValueError) as err:
        raise XcsFormatError(f"Not a valid .xs file: {err}") from err


def _decode_object(path: str, data: bytes) -> dict[str, Any]:
    try:
        value: Any = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as err:
        raise XcsFormatError(f"Not a valid .xs file: {path} is not valid JSON ({err}).") from err
    if not isinstance(value, dict):
        raise XcsFormatError(f"Not a valid .xs file: {path} is not a JSON object.")
    return value


def _decode_chunk(path: str, data: bytes) -> dict[str, Any]:
    chunk = _decode_object(path, data)
    if not isinstance(chunk.get("displays"), list):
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


def _variable_canvases(
    entries: Mapping[str, tuple[zipfile.ZipInfo, bytes]],
) -> list[tuple[str, dict[str, Any], BatchData]]:
    """Every canvas metadata entry that defines at least one native variable."""
    found: list[tuple[str, dict[str, Any], BatchData]] = []
    for path, (_, content) in entries.items():
        if not CANVAS_META_RE.match(path):
            continue
        meta = _decode_object(path, content)
        batch_data = meta.get("batchData")
        if isinstance(batch_data, dict) and batch_data.get("varList"):
            found.append((path, meta, batch_data))
    return found


def extract_xs_variables(data: BytesLike) -> list[XsCanvasVariableData]:
    """Returns xTool Studio's native "Variable Design" variables and rows.

    One entry per canvas that defines any (see variables.py for the
    format). These are unrelated to `{{token}}` placeholders. Files with
    no native variables, including everything saved before the feature
    existed, return `[]`.

    Raises:
        XcsFormatError: The data is not a valid archive or canvas metadata is not valid JSON.
    """
    results: list[XsCanvasVariableData] = []
    for path, meta, batch_data in _variable_canvases(_read_entries(data)):
        canvas_id = meta.get("id")
        if not isinstance(canvas_id, str):
            canvas_id = path.removeprefix("canvases/").removesuffix(".json")
        results.append(read_batch_data(canvas_id, batch_data))
    return results


def set_xs_variable_rows(data: BytesLike, rows: Iterable[XsVariableRowLike]) -> bytes:
    """Replaces the data rows of a `.xs` file's native variables.

    The design is left alone: xTool Studio fills in each row and lays
    out the text itself at batch time, so (unlike `render_xs_file`) no
    glyphs are regenerated and curved text keeps its curve. Each row's
    `values` is keyed by variable name; a variable a row leaves out gets
    its display's current text. When several canvases define variables,
    each takes the names it knows from every row. Every archive entry
    other than the changed `canvases/<canvasId>.json` files keeps its
    exact content.

    Raises:
        XcsFormatError: The data is not a valid archive.
        XcsVariableError: The file has no native variables, a row names a
            variable no canvas defines, a repeat count is not a positive
            integer, or a canvas has a non-TEXT variable.
    """
    row_list = [to_variable_row(row) for row in rows]
    entries = _read_entries(data)
    canvases = _variable_canvases(entries)
    if not canvases:
        raise XcsVariableError("Cannot set variable rows: this .xs file defines no variables.")

    known_names = dict.fromkeys(
        variable.get("name") for _, _, batch_data in canvases for variable in batch_data["varList"]
    )
    for index, row in enumerate(row_list):
        for name in row.values:
            if name not in known_names:
                known = ", ".join(f'"{known}"' for known in known_names)
                raise XcsVariableError(
                    f'Variable row {index} sets "{name}", which is not a variable in this file '
                    f"(known: {known})."
                )

    display_texts: dict[str, str] = {}
    for path, (_, content) in entries.items():
        if DISPLAYS_CHUNK_RE.match(path):
            for display in _chunk_displays(_decode_chunk(path, content)):
                if isinstance(display.get("id"), str) and isinstance(display.get("text"), str):
                    display_texts[display["id"]] = display["text"]

    replaced = {
        path: encode_json(
            {**meta, "batchData": replace_batch_rows(batch_data, row_list, display_texts)}
        )
        for path, meta, batch_data in canvases
    }
    return _write_archive(
        (info, replaced.get(path, content)) for path, (info, content) in entries.items()
    )


def _generate_xs_id(prefix: str) -> str:
    return f"{prefix}:{generate_uuid()}"


def _build_processing(
    canvas_ids: list[str], bindings: Iterable[XsProcessingBinding]
) -> tuple[dict[str, Any], dict[str, tuple[list[str], list[dict[str, Any]]]]]:
    """`profiles.json` contents plus each canvas's `LASER_PLANE` `profileRefs` and `bindings`.

    Identical settings share one profile even across canvases, each
    canvas referencing it through its own binding, as in real exports.
    """
    profiles: dict[str, Any] = {}
    profile_id_by_settings: dict[str, str] = {}
    by_canvas: dict[str, tuple[list[str], list[dict[str, Any]]]] = {
        canvas_id: ([], []) for canvas_id in canvas_ids
    }
    for binding in bindings:
        canvas_id = binding.canvas_id if binding.canvas_id is not None else canvas_ids[0]
        canvas_processing = by_canvas.get(canvas_id)
        if canvas_processing is None:
            raise XcsBuildError(
                f"Processing binding targets canvas {canvas_id}, which is not in the project."
            )
        settings_key = to_json([binding.processing_type, dict(binding.values)])
        profile_id = profile_id_by_settings.get(settings_key)
        if profile_id is None:
            profile_id = _generate_xs_id("profile")
            profile_id_by_settings[settings_key] = profile_id
            profiles[profile_id] = {
                "id": profile_id,
                "processingType": binding.processing_type,
                "values": dict(binding.values),
            }
        profile_refs, device_bindings = canvas_processing
        if profile_id not in profile_refs:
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
    return profiles, by_canvas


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


def _laser_plane_processing(
    canvas_id: str,
    profile_refs: list[str],
    bindings: list[dict[str, Any]],
    material: XsCanvasMaterial | None = None,
) -> dict[str, Any]:
    thickness = None
    if material is not None:
        thickness = (
            material.thickness if material.thickness is not None else material.material.thickness
        )
    return {
        "id": canvas_id,
        "activeMode": "LASER_PLANE",
        "modes": {
            "LASER_PLANE": {
                "ignoredDisplayIds": [],
                "data": {
                    "material": material.material.id if material is not None else 0,
                    "thickness": thickness,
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
                "bindings": bindings,
            }
        },
    }


def build_xs_archive(
    file: XCSFile,
    processing_bindings: Iterable[XsProcessingBinding] | None = None,
    device_code: str | None = None,
    variables: Iterable[XsCanvasVariables] | None = None,
    materials: Iterable[XsCanvasMaterial] | None = None,
    device_powers: Sequence[float] | None = None,
) -> bytes:
    """Packages a generated project (from `XCSGenerator.generate()`) as a `.xs` archive.

    You normally call `XCSGenerator.to_xs_bytes()` instead. Display
    objects carry over unchanged; the container metadata is built fresh.
    Every canvas is written as one `displays-0.json` chunk, and
    `file["canvasId"]` is the active canvas.

    `processing_bindings` become `profiles.json` entries and
    `LASER_PLANE` bindings; without them, set power and speed in xTool
    Studio. `device_code` defaults to `file["device"]["id"]`.
    `variables` adds xTool Studio's native "Variable Design" data (see
    variables.py); with none, no `batchData` is written at all.
    `materials` (see `XCSGenerator.set_material`) sets a canvas's
    `material` and `thickness` and adds its `materialNameMap` entry (see
    materials.py). A canvas without one keeps `material: 0` and
    `thickness: null`; with none at all, the device file has no
    `customProjectData`. `device_powers` (a `MachineProfile`'s `powers`)
    replaces the device file's `power` array, which is otherwise
    `[file["device"]["power"]]`.

    Raises:
        XcsBuildError: The project has no canvas, or a processing binding
            or material targets a canvas that is not in it.
        XcsVariableError: Variables target a missing canvas, a missing or
            non-TEXT display, or reuse a name.
    """
    if not file.get("canvas"):
        raise XcsBuildError("Cannot build a .xs archive from a project with no canvas.")

    canvas_ids = [canvas["id"] for canvas in file["canvas"]]
    active_canvas_id = file["canvasId"] if file.get("canvasId") in canvas_ids else canvas_ids[0]
    device_id = file["device"]["id"]
    profiles, by_canvas = _build_processing(canvas_ids, processing_bindings or [])

    active_variables = [entry for entry in variables or [] if entry.variables]
    for entry in active_variables:
        if entry.canvas_id not in canvas_ids:
            raise XcsVariableError(
                f"Variables target canvas {entry.canvas_id}, which is not in the project."
            )

    material_list = list(materials or [])
    material_name_map: dict[str, Any] = {}
    for selected in material_list:
        if selected.canvas_id not in canvas_ids:
            raise XcsBuildError(
                f"Material targets canvas {selected.canvas_id}, which is not in the project."
            )
        material_name_map[selected.canvas_id] = {
            "id": selected.material.id,
            "name": dict(selected.material.names),
            **(
                {"thickness": selected.material.name_map_thickness}
                if selected.material.name_map_thickness is not None
                else {}
            ),
        }

    canvas_entries: dict[str, bytes] = {}
    device_processing: dict[str, Any] = {}
    for canvas in file["canvas"]:
        canvas_id = canvas["id"]
        canvas_variables = next(
            (entry for entry in active_variables if entry.canvas_id == canvas_id), None
        )
        displays: list[XcsDisplay] = list(canvas["displays"])  # type: ignore[arg-type]
        batch_data: BatchData | None = empty_batch_data() if active_variables else None
        if canvas_variables is not None:
            batch_data, displays = build_canvas_variables(displays, canvas_variables)

        canvas_entries[f"canvases/{canvas_id}.json"] = encode_json(
            {
                "id": canvas_id,
                "title": canvas["title"],
                "hidden": False,
                "layerData": canvas["layerData"],
                "groupData": canvas["groupData"],
                **({"batchData": batch_data} if batch_data is not None else {}),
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
        )
        canvas_entries[f"canvases/{canvas_id}/displays-0.json"] = encode_json(
            {"canvasId": canvas_id, "chunkIndex": 0, "displays": displays}
        )
        profile_refs, device_bindings = by_canvas[canvas_id]
        canvas_material = next(
            (entry for entry in material_list if entry.canvas_id == canvas_id), None
        )
        device_processing[canvas_id] = _laser_plane_processing(
            canvas_id, profile_refs, device_bindings, canvas_material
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
                "activeCanvasId": active_canvas_id,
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
                "modules": {"canvases": canvas_ids, "devices": [device_id]},
                "cover": "resources/project-cover.png",
                "customProjectData": {"projectTraceID": file["projectTraceID"]},
            }
        ),
        "profiles.json": encode_json({"profiles": profiles}),
        **canvas_entries,
        f"devices/device-{device_id}.json": encode_json(
            {
                "id": device_id,
                "deviceCode": device_code if device_code is not None else device_id,
                "extId": file["extId"],
                "extName": file["extName"],
                "power": (
                    list(device_powers) if device_powers is not None else [file["device"]["power"]]
                ),
                "processing": device_processing,
                **(
                    {"customProjectData": {"materialNameMap": material_name_map}}
                    if material_list
                    else {}
                ),
            }
        ),
        **_cover_entries(file["cover"]),
    }
    return _write_archive(entries.items())
