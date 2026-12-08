"""Multi-canvas projects and xTool Studio variables (npm 0.9.0 features)."""

from __future__ import annotations

import base64
import io
import json
import re
import zipfile
from dataclasses import asdict
from typing import Any

import pytest

from conftest import FIXTURES, assert_matches
from unofficial_xcs_writer import (
    Processing,
    XcsBuildError,
    XcsFont,
    XCSGenerator,
    XcsVariableError,
    XsCanvasVariables,
    XsProcessingBinding,
    XsVariableDefinition,
    XsVariableRow,
    build_xs_archive,
    create_xcs,
    extract_xs_variables,
    layout_glyph_text,
    set_xs_variable_rows,
)
from unofficial_xcs_writer._jsutil import to_json

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TIME_KEYS = {"created", "modify", "savedAt", "createdAt", "varCreatedAt"}
CUTTING = Processing("VECTOR_CUTTING", {"power": 80, "speed": 10})
ENGRAVING = Processing("VECTOR_ENGRAVING", {"power": 20, "speed": 300})
ROWS = [XsVariableRow({"Last Name": "Z"}), XsVariableRow({"First": "Q"}, 3)]


@pytest.fixture(scope="module")
def js_variables() -> dict[str, Any]:
    """npm 0.9.0 output for the same build calls, see `build_like_js`."""
    return json.loads((FIXTURES / "js_variables.json").read_text(encoding="utf-8"))


def entries_of(data: bytes) -> list[tuple[str, Any]]:
    """Archive entries in order: parsed JSON, or raw bytes for other files."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return [
            (name, json.loads(archive.read(name)) if name.endswith(".json") else archive.read(name))
            for name in archive.namelist()
        ]


def js_entries(raw: list[list[Any]]) -> list[tuple[str, Any]]:
    return [
        (name, value["json"] if "json" in value else base64.b64decode(value["b64"]))
        for name, value in raw
    ]


def normalize(entries: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    """Replaces random ids (by order of first appearance) and timestamps.

    Two archives with the same structure then compare equal, whichever
    order their ids were generated in.
    """
    mapping: dict[str, str] = {}

    def rename(text: str) -> str:
        return UUID_RE.sub(lambda m: mapping.setdefault(m.group(), f"<id{len(mapping)}>"), text)

    def zero_times(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: 0 if k in TIME_KEYS else zero_times(v) for k, v in value.items()}
        if isinstance(value, list):
            return [zero_times(item) for item in value]
        return value

    result: list[tuple[str, Any]] = []
    for name, content in entries:
        name = rename(name)
        if isinstance(content, bytes):
            result.append((name, content))
        else:
            result.append((name, zero_times(json.loads(rename(to_json(content))))))
    return result


def assert_same_archive(actual: list[tuple[str, Any]], expected: list[tuple[str, Any]]) -> None:
    actual_norm, expected_norm = normalize(actual), normalize(expected)
    assert [name for name, _ in actual_norm] == [name for name, _ in expected_norm]
    for (name, a), (_, e) in zip(actual_norm, expected_norm, strict=True):
        assert_matches(a, e, name)


def build_like_js(font: XcsFont) -> XCSGenerator:
    """The same calls the npm fixture script makes."""
    return (
        create_xcs("P2S")
        .add_text(
            "Millers",
            10,
            10,
            variable="Last Name",
            layout=layout_glyph_text(font, "Millers", 8, 10, 10),
            processing=CUTTING,
        )
        .add_text("Static", 0, 30, processing=CUTTING)
        .add_text("Jo", 0, 50, variable="First", align="left")
        .add_variable_row({"Last Name": "McQuiston"})
        .add_variable_row({"Last Name": "Smith", "First": "Al"}, 2)
        .add_canvas()
        .add_path("M0 0L10 0L10 10Z", 0, 0, 10, 10, processing=CUTTING)
        .add_path("M0 0L5 5", 1, 1, 5, 5, processing=ENGRAVING)
        .add_text("X", 0, 0, variable="Last Name")
        .add_layer("#ff0000", "Red", 2)
        .add_canvas("Third")
        .add_bitmap("iVBORw0KGgo=", 1, 2, 10, 5, 100, 50)
    )


def as_js(data: list[Any]) -> list[Any]:
    """`extract_xs_variables` output in the npm package's JSON shape."""
    renamed = {"canvas_id": "canvasId", "display_ids": "displayIds"}

    def convert(value: Any) -> Any:
        if isinstance(value, dict):
            return {renamed.get(k, k): convert(v) for k, v in value.items()}
        if isinstance(value, list):
            return [convert(item) for item in value]
        return value

    return [convert(asdict(item)) for item in data]


# --- parity with npm 0.9.0 ---------------------------------------------------


def test_built_xs_matches_npm(font: XcsFont, js_variables: dict[str, Any]) -> None:
    actual = entries_of(build_like_js(font).to_xs_bytes())
    assert_same_archive(actual, js_entries(js_variables["built"]))


def test_built_xcs_matches_npm(font: XcsFont, js_variables: dict[str, Any]) -> None:
    actual = json.loads(build_like_js(font).to_bytes())
    assert_same_archive([("xcs", actual)], [("xcs", js_variables["builtXcs"])])


def test_no_variables_writes_no_batch_data(js_variables: dict[str, Any]) -> None:
    actual = entries_of(
        create_xcs("S1").add_path("M0 0L1 1", 0, 0, 1, 1, processing=CUTTING).to_xs_bytes()
    )
    assert_same_archive(actual, js_entries(js_variables["plainNoVariables"]))
    assert not any("batchData" in json.dumps(c) for n, c in actual if n.endswith(".json"))


def test_extract_matches_npm(js_variables: dict[str, Any]) -> None:
    data = base64.b64decode(js_variables["builtXsBase64"])
    assert as_js(extract_xs_variables(data)) == js_variables["extract"]
    assert js_variables["extractPlain"] == []


def test_set_rows_matches_npm(js_variables: dict[str, Any]) -> None:
    data = base64.b64decode(js_variables["builtXsBase64"])
    rows = [{"values": row["values"], "repeat": row.get("repeat")} for row in js_variables["rows"]]
    actual = entries_of(set_xs_variable_rows(data, rows))
    assert_same_archive(actual, js_entries(js_variables["set"]))


# --- behavior ----------------------------------------------------------------


def test_round_trip(font: XcsFont) -> None:
    data = build_like_js(font).to_xs_bytes()
    first, second = extract_xs_variables(data)
    assert [v.name for v in first.variables] == ["Last Name", "First"]
    assert first.rows == [
        XsVariableRow({"Last Name": "McQuiston", "First": "Jo"}, 1),
        XsVariableRow({"Last Name": "Smith", "First": "Al"}, 2),
    ]
    assert second.rows == [XsVariableRow({"Last Name": "X"}, 1)]  # default row

    updated = extract_xs_variables(set_xs_variable_rows(data, ROWS))
    assert updated[0].rows == [
        XsVariableRow({"Last Name": "Z", "First": "Jo"}, 1),
        XsVariableRow({"Last Name": "Millers", "First": "Q"}, 3),
    ]
    assert updated[1].rows == [
        XsVariableRow({"Last Name": "Z"}, 1),
        XsVariableRow({"Last Name": "X"}, 3),
    ]


def test_set_rows_keeps_other_entries(font: XcsFont) -> None:
    data = build_like_js(font).to_xs_bytes()
    before, after = dict(entries_of(data)), dict(entries_of(set_xs_variable_rows(data, ROWS)))
    assert list(before) == list(after)
    changed = [name for name in before if before[name] != after[name]]
    assert len(changed) == 2 and all(name.count("/") == 1 for name in changed)


def test_multi_canvas_xcs() -> None:
    project = create_xcs().add_path("M0 0", 0, 0, 1, 1).add_canvas("B").add_canvas().generate()
    assert [c["title"] for c in project["canvas"]] == ["{panel}1", "B", "{panel}3"]
    assert project["canvasId"] == project["canvas"][0]["id"]
    assert [len(c["displays"]) for c in project["canvas"]] == [1, 0, 0]
    assert all("#00befe" in c["layerData"] for c in project["canvas"])


def test_set_rows_errors() -> None:
    plain = create_xcs().add_text("x", 0, 0).to_xs_bytes()
    with pytest.raises(XcsVariableError, match="defines no variables"):
        set_xs_variable_rows(plain, [])
    with_vars = create_xcs().add_text("x", 0, 0, variable="Name").to_xs_bytes()
    with pytest.raises(XcsVariableError, match=r'row 0 sets "Nope".*known: "Name"'):
        set_xs_variable_rows(with_vars, [{"values": {"Nope": "1"}}])
    with pytest.raises(XcsVariableError, match="positive integer"):
        set_xs_variable_rows(with_vars, [XsVariableRow({"Name": "a"}, 0)])


@pytest.mark.parametrize("repeat", [0, -1, 1.5, True])
def test_bad_repeat(repeat: Any) -> None:
    generator = create_xcs().add_text("x", 0, 0, variable="Name")
    with pytest.raises(XcsVariableError, match="positive integer"):
        generator.add_variable_row({"Name": "a"}, repeat)


def test_builder_variable_errors() -> None:
    with pytest.raises(XcsVariableError, match="must not be empty"):
        create_xcs().add_text("x", 0, 0, variable="")
    with pytest.raises(XcsVariableError, match="already exists"):
        create_xcs().add_text("x", 0, 0, variable="A").add_text("y", 0, 0, variable="A")
    with pytest.raises(XcsVariableError, match="not a variable on the current canvas"):
        create_xcs().add_text("x", 0, 0, variable="A").add_canvas().add_variable_row({"A": "1"})
    # The same name is fine on another canvas.
    create_xcs().add_text("x", 0, 0, variable="A").add_canvas().add_text("y", 0, 0, variable="A")


def test_build_archive_errors() -> None:
    project = create_xcs().add_path("M0 0", 0, 0, 1, 1).generate()
    path_id = project["canvas"][0]["displays"][0]["id"]
    with pytest.raises(XcsBuildError, match="not in the project"):
        build_xs_archive(project, [XsProcessingBinding("VECTOR_CUTTING", {}, [path_id], "nope")])
    with pytest.raises(XcsVariableError, match="not in the project"):
        build_xs_archive(
            project, variables=[XsCanvasVariables("nope", [XsVariableDefinition("A", path_id)], [])]
        )
    canvas_id = project["canvas"][0]["id"]
    with pytest.raises(XcsVariableError, match="only TEXT variables"):
        build_xs_archive(
            project,
            variables=[XsCanvasVariables(canvas_id, [XsVariableDefinition("A", path_id)], [])],
        )


def test_generated_xcs_displays_are_not_modified(font: XcsFont) -> None:
    generator = create_xcs().add_text("x", 0, 0, variable="Name")
    generator.to_xs_bytes()
    text = generator.generate()["canvas"][0]["displays"][0]
    assert text["customData"] == {}
