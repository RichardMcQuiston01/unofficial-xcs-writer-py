"""xTool Studio's native "Variable Design" (batch) data in `.xs` files.

This is separate from this library's own `{{token}}` substitution
(see substitution.py), which rewrites text and regenerates glyphs
itself. With native variables, xTool Studio does the substitution and
layout at batch time; the file only stores the variable definitions
and the data rows.

Reverse-engineered from a single xTool Studio v1.11.9 export (one TEXT
variable, one data row, repeat count 1). Variables live in two places:

1. `canvases/<canvasId>.json`'s `batchData`:

   - `entryType`: `"VARIABLE_DESIGN"` on a canvas that has variables,
     `"BATCH_TEMPLATE"` (with only an empty `bindings` list) on the same
     project's other canvases.
   - `varList`: the definitions, `{id, name, type: "TEXT", attr: {fitType,
     textLayout, align}}`. A variable's `id` equals its display's id.
   - `bindings`: `{columnId: <variable id>, displayId, instanceOrder, createdAt}`.
   - `importData`: `{<rowId>: {order, data: [{id, varID, resourceId,
     sourceData: {text}}]}}`, one entry per row and one cell per variable.
   - `rowRepeatCounts`: `{<rowId>: <copies>}`.

2. The bound display's `customData`, as a back-reference: `varID`,
   `varInstanceOrder`, `varCreatedAt`, and the same three again under
   `batchTemplateVarBinding`.

The bound display keeps its design-time `text`/`charJSONs`.

Not shown by the sample, so not supported: non-TEXT variables, a
variable bound to more than one display, and `attr` values other than
`autoWidth`. This module only writes what the sample shows, and refuses
to rewrite rows for anything else.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from ._jsutil import generate_uuid
from .errors import XcsVariableError
from .types import (
    XcsDisplay,
    XsCanvasVariableData,
    XsCanvasVariables,
    XsVariableInfo,
    XsVariableRow,
    XsVariableRowLike,
)

BatchData = dict[str, Any]
"""The `batchData` object of a `canvases/<canvasId>.json` entry."""


def empty_batch_data() -> BatchData:
    """What xTool Studio writes on a canvas with no variables, in a project that has some."""
    return {"entryType": "BATCH_TEMPLATE", "bindings": []}


def _check_repeat(repeat: Any) -> int:
    is_integer = isinstance(repeat, int) or (isinstance(repeat, float) and repeat.is_integer())
    if isinstance(repeat, bool) or not is_integer or repeat < 1:
        raise XcsVariableError(
            f"Variable row repeat count must be a positive integer, got {repeat!r}."
        )
    return int(repeat)


def to_variable_row(row: XsVariableRowLike) -> XsVariableRow:
    """Accepts an `XsVariableRow` or a dict like `{"values": {...}, "repeat": 2}`.

    Raises:
        XcsVariableError: `repeat` is not a positive integer.
    """
    if isinstance(row, XsVariableRow):
        return XsVariableRow(dict(row.values), _check_repeat(row.repeat))
    repeat = row.get("repeat")
    return XsVariableRow(
        dict(row.get("values") or {}), _check_repeat(1 if repeat is None else repeat)
    )


def _quoted_names(names: Iterable[str]) -> str:
    return ", ".join(f'"{name}"' for name in names)


def _build_rows(
    variables: Sequence[Mapping[str, Any]],
    rows: Sequence[XsVariableRow],
    defaults: Mapping[str, str],
) -> dict[str, Any]:
    """Builds `importData` and `rowRepeatCounts`.

    `defaults` maps a variable id to the value used when a row leaves
    it out. With no rows at all, one row of defaults is written.
    """
    names = dict.fromkeys(variable["name"] for variable in variables)
    import_data: dict[str, Any] = {}
    row_repeat_counts: dict[str, int] = {}
    effective_rows = list(rows) or [XsVariableRow({})]

    for order, row in enumerate(effective_rows):
        for name in row.values:
            if name not in names:
                raise XcsVariableError(
                    f'Variable row {order} sets "{name}", which is not a variable on this '
                    f"canvas (known: {_quoted_names(names)})."
                )
        repeat = _check_repeat(row.repeat)
        row_id = generate_uuid()
        row_repeat_counts[row_id] = repeat
        import_data[row_id] = {
            "order": order,
            "data": [
                {
                    "id": generate_uuid(),
                    "varID": variable["id"],
                    "resourceId": generate_uuid(),
                    "sourceData": {
                        "text": _first_not_none(
                            row.values.get(variable["name"]), defaults.get(variable["id"]), ""
                        )
                    },
                }
                for variable in variables
            ],
        }

    return {"importData": import_data, "rowRepeatCounts": row_repeat_counts}


def _first_not_none(*values: str | None) -> str:
    return next(value for value in values if value is not None)


def build_canvas_variables(
    displays: Sequence[XcsDisplay], canvas_variables: XsCanvasVariables
) -> tuple[BatchData, list[XcsDisplay]]:
    """Builds a generated canvas's `batchData`.

    Returns the batch data and the displays, with the variable
    back-reference added to each bound display's `customData`. Bound
    displays are copied, so the caller's own display dicts (shared with
    `.xcs` output) stay untouched.

    Raises:
        XcsVariableError: A variable names a missing or non-TEXT display,
            or a name is used twice.
    """
    created_at = int(time.time() * 1000)
    displays_by_id = {display.get("id"): display for display in displays}
    defaults: dict[str, str] = {}
    seen_names: set[str] = set()
    var_list: list[dict[str, Any]] = []

    for variable in canvas_variables.variables:
        display = displays_by_id.get(variable.display_id)
        if display is None:
            raise XcsVariableError(
                f'Variable "{variable.name}" is bound to display {variable.display_id}, '
                f"which is not on canvas {canvas_variables.canvas_id}."
            )
        if display.get("type") != "TEXT":
            raise XcsVariableError(
                f'Variable "{variable.name}" is bound to a {display.get("type")} display; '
                "only TEXT variables are supported."
            )
        if variable.name in seen_names:
            raise XcsVariableError(f'Duplicate variable name "{variable.name}" on one canvas.')
        seen_names.add(variable.name)
        text = display.get("text")
        defaults[variable.display_id] = text if text is not None else ""

        style = display.get("style")
        align = style.get("align") if isinstance(style, dict) else None
        var_list.append(
            {
                "id": variable.display_id,
                "attr": {
                    "fitType": "autoWidth",
                    "textLayout": "autoWidth",
                    "align": align if align is not None else "center",
                },
                "name": variable.name,
                "type": "TEXT",
            }
        )

    bound_ids = {variable["id"] for variable in var_list}
    bound_displays: list[XcsDisplay] = []
    for display in displays:
        if display.get("id") not in bound_ids:
            bound_displays.append(display)
            continue
        binding = {"varID": display["id"], "varInstanceOrder": 1, "varCreatedAt": created_at}
        custom_data = display.get("customData")
        bound_displays.append(
            {
                **display,
                "customData": {
                    **(custom_data if isinstance(custom_data, dict) else {}),
                    **binding,
                    "batchTemplateVarBinding": dict(binding),
                },
            }
        )

    batch_data: BatchData = {
        "entryType": "VARIABLE_DESIGN",
        "varList": var_list,
        "bindings": [
            {
                "columnId": variable["id"],
                "displayId": variable["id"],
                "instanceOrder": 1,
                "createdAt": created_at,
            }
            for variable in var_list
        ],
        **_build_rows(var_list, canvas_variables.rows, defaults),
    }
    return batch_data, bound_displays


def _bindings(batch_data: Mapping[str, Any]) -> list[dict[str, Any]]:
    bindings = batch_data.get("bindings")
    return [binding for binding in bindings or [] if isinstance(binding, dict)]


def read_batch_data(canvas_id: str, batch_data: Mapping[str, Any]) -> XsCanvasVariableData:
    """Reads a canvas's variables and data rows out of its `batchData`."""
    var_list = batch_data.get("varList") or []
    name_by_id = {variable.get("id"): variable.get("name") for variable in var_list}
    bindings = _bindings(batch_data)

    variables = [
        XsVariableInfo(
            id=variable.get("id"),
            name=variable.get("name"),
            type=variable.get("type"),
            display_ids=[
                binding.get("displayId", "")
                for binding in sorted(
                    (b for b in bindings if b.get("columnId") == variable.get("id")),
                    key=lambda b: b.get("instanceOrder", 0),
                )
            ],
        )
        for variable in var_list
    ]

    repeat_counts = batch_data.get("rowRepeatCounts") or {}
    rows: list[XsVariableRow] = []
    import_data = batch_data.get("importData") or {}
    for row_id, row in sorted(import_data.items(), key=lambda item: item[1].get("order", 0)):
        values: dict[str, str] = {}
        for cell in row.get("data") or []:
            name = name_by_id.get(cell.get("varID"))
            source = cell.get("sourceData")
            text = source.get("text") if isinstance(source, dict) else None
            if name is not None and isinstance(text, str):
                values[name] = text
        repeat = repeat_counts.get(row_id)
        rows.append(XsVariableRow(values, repeat if repeat is not None else 1))

    return XsCanvasVariableData(canvas_id=canvas_id, variables=variables, rows=rows)


def replace_batch_rows(
    batch_data: Mapping[str, Any],
    rows: Sequence[XsVariableRow],
    display_texts: Mapping[str, str],
) -> BatchData:
    """Returns a copy of `batch_data` with its data rows replaced.

    `display_texts` (display id to current text) supplies the value for
    any variable a row leaves out. Only names belonging to this canvas
    are applied, so one row list can serve several canvases.

    Raises:
        XcsVariableError: The canvas has a non-TEXT variable.
    """
    var_list = batch_data.get("varList") or []
    unsupported = next((v for v in var_list if v.get("type") != "TEXT"), None)
    if unsupported is not None:
        raise XcsVariableError(
            f'Cannot set rows: variable "{unsupported.get("name")}" has type '
            f'"{unsupported.get("type")}", and only TEXT variables are supported.'
        )

    names = {variable.get("name") for variable in var_list}
    bindings = _bindings(batch_data)
    defaults: dict[str, str] = {}
    for variable in var_list:
        binding = next((b for b in bindings if b.get("columnId") == variable.get("id")), None)
        variable_id = variable.get("id", "")
        display_id = binding.get("displayId", variable_id) if binding else variable_id
        defaults[variable_id] = display_texts.get(display_id, "")

    canvas_rows = [
        XsVariableRow(
            {name: value for name, value in row.values.items() if name in names}, row.repeat
        )
        for row in rows
    ]
    return {**batch_data, **_build_rows(var_list, canvas_rows, defaults)}
