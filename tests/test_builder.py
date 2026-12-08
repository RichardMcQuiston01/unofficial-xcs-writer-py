from __future__ import annotations

import json

from unofficial_xcs_writer import (
    XTOOL_MACHINES,
    MachineProfile,
    XCSGenerator,
    assert_xcs_format,
    create_xcs,
    font_size_points,
    layout_glyph_text,
    load_default_font,
)


def test_machine_catalog() -> None:
    assert len(XTOOL_MACHINES) == 13
    project = create_xcs("F2 Ultra UV").generate()
    assert project["extId"] == "GS009-CLASS-4"
    assert project["extName"] == "F2 Ultra UV"
    assert project["device"] == {
        "id": "GS009-CLASS-4",
        "power": 5,
        "data": {"dataType": "Map", "value": []},
        "materialList": [],
        "materialTypeList": [],
        "customProjectData": {},
    }


def test_raw_device_id_and_custom_profile() -> None:
    raw = XCSGenerator(device_id="Custom-1")
    assert (raw.device_id, raw.ext_name, raw.device_code, raw.device_power) == (
        "Custom-1",
        "Custom-1",
        None,
        55,
    )
    custom = XCSGenerator(MachineProfile("X", "XID", "X Name", 30, "XC"), device_power=12)
    assert (custom.device_id, custom.ext_name, custom.device_code, custom.device_power) == (
        "XID",
        "X Name",
        "XC",
        12,
    )


def test_text_with_layout() -> None:
    font = load_default_font()
    layout = layout_glyph_text(font, "Hello", 8, 10, 12)
    assert layout is not None
    project = (
        create_xcs()
        .add_text("Hello", 0, 0, font_family="Arial", font_size=font_size_points(8), layout=layout)
        .generate()
    )
    text = project["canvas"][0]["displays"][0]
    assert text["type"] == "TEXT"
    assert (text["x"], text["y"], text["offsetY"]) == (10, 12, 12)
    assert text["style"]["fontFamily"] == "Arial"
    assert abs(text["style"]["fontSize"] - 22.677165354330707) < 1e-12
    assert text["charJSONs"] is layout.char_jsons


def test_text_without_layout_uses_placeholders() -> None:
    text = create_xcs().add_text("ab a", 1, 2).generate()["canvas"][0]["displays"][0]
    assert set(text["fontData"]["glyphData"]) == {"a", "b", " "}
    assert text["charJSONs"] == []
    assert text["offsetY"] == 2 + 72 * 0.3


def test_bitmap_and_layers() -> None:
    generator = (
        create_xcs()
        .add_bitmap("iVBORw0KGgo=", 5, 5, 50, 25, 500, 250)
        .add_layer("#ff0000", "Red", 2)
    )
    project = generator.generate()
    bitmap = project["canvas"][0]["displays"][0]
    assert bitmap["url"] == "data:image/png;base64,iVBORw0KGgo="
    assert bitmap["scale"] == {"x": 0.1, "y": 0.1}
    assert abs(bitmap["dpi"]["dpiX"] - 254) < 1e-9
    assert project["canvas"][0]["layerData"] == {
        "#00befe": {"name": "{Cyan}", "order": 1, "visible": True},
        "#ff0000": {"name": "Red", "order": 2, "visible": True},
    }


def test_xcs_output_is_compact_js_style_json() -> None:
    data = create_xcs().add_path("M0 0L1 1", 0, 0, 1.0, 2.5).to_bytes()
    assert_xcs_format(data)
    text = data.decode()
    assert '"width":1,' in text and '"height":2.5' in text
    assert ": " not in text
    assert json.loads(text)["ua"] == "unofficial-xcs-writer"


def test_every_machine_exports() -> None:
    for name in XTOOL_MACHINES:
        assert create_xcs(name).to_xs_bytes()
