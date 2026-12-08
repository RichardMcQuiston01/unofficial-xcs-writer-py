from __future__ import annotations

import io
import json
import zipfile

import pytest

from unofficial_xcs_writer import (
    Processing,
    XcsBuildError,
    XcsFormatError,
    XcsVariable,
    assert_xs_format,
    build_xs_archive,
    create_xcs,
    extract_xs_tokens,
    layout_glyph_text,
    render_xs_file,
    validate_xs_format,
)


def entries(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def make_archive(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_built_archive_structure() -> None:
    cut = Processing("VECTOR_CUTTING", {"power": 80, "speed": 10})
    data = (
        create_xcs("P2S")
        .add_path("M0 0L10 0L10 10Z", 0, 0, 10, 10, processing=cut)
        .add_path(
            "M0 0L5 5",
            0,
            0,
            5,
            5,
            processing=Processing("VECTOR_CUTTING", {"power": 80, "speed": 10}),
        )
        .add_text("{{Name}}", 0, 20, processing=Processing("VECTOR_ENGRAVING", {"power": 20}))
        .to_xs_bytes()
    )
    assert validate_xs_format(data) is None
    files = entries(data)
    assert files[".format"] == b"v2"
    project = json.loads(files["project.json"])
    canvas_id = project["activeCanvasId"]
    chunk = json.loads(files[f"canvases/{canvas_id}/displays-0.json"])
    assert len(chunk["displays"]) == 3
    device = json.loads(files["devices/device-P2S.json"])
    assert device["deviceCode"] == "ZY013"
    assert device["power"] == [55]
    mode = device["processing"][canvas_id]["modes"]["LASER_PLANE"]
    assert len(mode["profileRefs"]) == 2  # identical settings share one profile
    assert [len(binding["displayIds"]) for binding in mode["bindings"]] == [2, 1]
    profiles = json.loads(files["profiles.json"])["profiles"]
    assert {profile["processingType"] for profile in profiles.values()} == {
        "VECTOR_CUTTING",
        "VECTOR_ENGRAVING",
    }
    assert files["resources/project-cover.png"].startswith(b"\x89PNG")
    assert extract_xs_tokens(data) == ["Name"]


def test_render_xs_changes_only_display_chunks(font: object) -> None:
    template = create_xcs().add_text("Hi {{Name}}", 0, 0).add_path("M0 0L1 1", 0, 0, 1, 1)
    data = template.to_xs_bytes()
    output = render_xs_file(data, [XcsVariable("Name")], {"Name": "Ann"})
    before, after = entries(data), entries(output)
    assert list(before) == list(after)
    for name in before:
        if "/displays-" in name:
            text = json.loads(after[name])["displays"][0]
            assert text["text"] == "Hi Ann"
            assert len(text["charJSONs"]) == 5
        else:
            assert before[name] == after[name], name


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"not a zip", "Not a valid .xs file"),
        (make_archive({"project.json": b"{}"}), "missing .format"),
        (make_archive({".format": b"v3", "project.json": b"{}"}), 'version "v3"'),
        (make_archive({".format": b"v2"}), "missing project.json"),
    ],
)
def test_invalid_xs(data: bytes, message: str) -> None:
    assert message in (validate_xs_format(data) or "")
    with pytest.raises(XcsFormatError, match=message):
        assert_xs_format(data)


def test_bad_chunk_json_is_reported() -> None:
    data = make_archive(
        {".format": b"v2", "project.json": b"{}", "canvases/c/displays-0.json": b"{bad"}
    )
    with pytest.raises(XcsFormatError, match=r"displays-0\.json is not valid JSON"):
        extract_xs_tokens(data)


def test_build_requires_canvas() -> None:
    project = create_xcs().generate()
    project["canvas"] = []
    with pytest.raises(XcsBuildError):
        build_xs_archive(project)


def test_layout_survives_xs(font: object) -> None:
    from unofficial_xcs_writer import load_default_font

    layout = layout_glyph_text(load_default_font(), "Hi", 8, 10, 10)
    assert layout is not None
    data = create_xcs().add_text("Hi", 0, 0, layout=layout).to_xs_bytes()
    files = entries(data)
    chunk_name = next(name for name in files if "/displays-" in name)
    display = json.loads(files[chunk_name])["displays"][0]
    assert display["x"] == 10 and display["y"] == 10
    assert len(display["charJSONs"]) == 2
