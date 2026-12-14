"""Materials (npm 0.10.0) and X1 laser modules, checked against npm output."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

import pytest

from conftest import FIXTURES
from test_variables import entries_of, js_entries, normalize
from unofficial_xcs_writer import (
    XTOOL_MACHINES,
    XTOOL_MATERIALS,
    MaterialProfile,
    Processing,
    XcsBuildError,
    XsCanvasMaterial,
    build_xs_archive,
    create_xcs,
)

CUTTING = Processing("VECTOR_CUTTING", {"power": 80, "speed": 10})
UV_ENGRAVING = Processing("VECTOR_ENGRAVING", {"power": 20, "speed": 300, "laser": "5@uv"})
BASSWOOD = MaterialProfile(name="Basswood", id=1, names={"en": "Basswood"}, thickness=3)


@pytest.fixture(scope="module")
def js_materials() -> dict[str, Any]:
    """npm output (RichardMcQuiston01/unofficial-xcs-writer#30 build) for the calls below."""
    return json.loads((FIXTURES / "js_materials.json").read_text(encoding="utf-8"))


def assert_same_archive(python_bytes: bytes, js_raw: list[list[Any]]) -> None:
    assert normalize(entries_of(python_bytes)) == normalize(js_entries(js_raw))


def test_material_catalog_matches_npm(js_materials: dict[str, Any]) -> None:
    expected = js_materials["materialsCatalog"]
    assert list(XTOOL_MATERIALS) == list(expected)
    for key, profile in XTOOL_MATERIALS.items():
        js = expected[key]
        assert profile.name == js["name"] == key
        assert profile.id == js["id"]
        assert profile.names == js["names"]
        assert profile.thickness == js["thickness"]
        assert profile.name_map_thickness == js.get("nameMapThickness")


def test_x1_machine_matches_npm(js_materials: dict[str, Any]) -> None:
    js = js_materials["x1Machine"]
    x1 = XTOOL_MACHINES["X1"]
    assert (x1.name, x1.ext_id, x1.ext_name, x1.device_code, x1.default_power) == (
        js["name"],
        js["extId"],
        js["extName"],
        js["deviceCode"],
        js["defaultPower"],
    )
    assert list(x1.powers or ()) == js["powers"]
    assert dict(x1.laser_modules or {}) == js["laserModules"]


def test_materials_archive_matches_npm(js_materials: dict[str, Any]) -> None:
    data = (
        create_xcs("P2S")
        .add_path("M0 0L1 1", 0, 0, 1, 1, processing=CUTTING)
        .set_material('1/8"(3mm) Birch Plywood')
        .add_canvas()
        .add_path("M0 0L1 1", 0, 0, 1, 1, processing=CUTTING)
        .add_canvas()
        .set_material("Black PU Leather", 1.5)
        .add_canvas()
        .set_material(BASSWOOD)
        .to_xs_bytes()
    )
    assert_same_archive(data, js_materials["materials"])


def test_x1_module_archive_matches_npm(js_materials: dict[str, Any]) -> None:
    data = (
        create_xcs("X1", laser_module="MOPA 60W")
        .add_path("M0 0L1 1", 0, 0, 1, 1, processing=CUTTING)
        .add_path("M0 0L2 2", 0, 0, 2, 2, processing=UV_ENGRAVING)
        .add_path("M0 0L3 3", 0, 0, 3, 3, processing=CUTTING)
        .to_xs_bytes()
    )
    assert_same_archive(data, js_materials["x1"])


def test_x1_without_module_and_power_override_match_npm(js_materials: dict[str, Any]) -> None:
    plain = create_xcs("X1").add_path("M0 0L1 1", 0, 0, 1, 1, processing=CUTTING)
    assert_same_archive(plain.to_xs_bytes(), js_materials["x1NoModule"])
    powered = create_xcs("X1", device_power=30).add_path("M0 0L1 1", 0, 0, 1, 1, processing=CUTTING)
    assert_same_archive(powered.to_xs_bytes(), js_materials["x1Power"])


def test_x1_xcs_output_ignores_module(js_materials: dict[str, Any]) -> None:
    project = (
        create_xcs("X1", laser_module="UV 5W")
        .add_path("M0 0L1 1", 0, 0, 1, 1, processing=CUTTING)
        .generate()
    )
    expected = js_materials["x1Xcs"]
    for key in ("extId", "extName", "device"):
        assert project[key] == expected[key]  # type: ignore[literal-required]


def test_material_errors_match_npm(js_materials: dict[str, Any]) -> None:
    errors = js_materials["errors"]
    with pytest.raises(XcsBuildError) as unknown:
        create_xcs().set_material("Nope")
    assert str(unknown.value) == errors["unknownMaterial"]
    with pytest.raises(XcsBuildError) as zero:
        create_xcs().set_material("Black Silicone", 0)
    assert str(zero.value) == errors["badThickness"]
    for bad in (float("nan"), float("inf"), -1, True):
        with pytest.raises(XcsBuildError, match="positive number of mm"):
            create_xcs().set_material("Black Silicone", bad)


def test_laser_module_errors() -> None:
    # npm names the option `laserModule`; the messages otherwise match.
    with pytest.raises(XcsBuildError, match='but machine "P2S" has no laser modules'):
        create_xcs("P2S", laser_module="MOPA 60W")
    with pytest.raises(XcsBuildError, match='but machine "unknown" has no laser modules'):
        create_xcs("Raw", laser_module="MOPA 60W")
    with pytest.raises(XcsBuildError, match="Expected one of: Fiber 30W, MOPA 60W, UV 5W"):
        create_xcs("X1", laser_module="CO2")


def test_set_material_replaces_and_targets_current_canvas() -> None:
    generator = create_xcs().set_material("Blue Denim").set_material("Black Silicone")
    generator.add_canvas()
    device = dict(entries_of(generator.to_xs_bytes()))["devices/device-P2S.json"]
    first, second = (mode["modes"]["LASER_PLANE"]["data"] for mode in device["processing"].values())
    assert (first["material"], first["thickness"]) == (861, 2.3)
    assert (second["material"], second["thickness"]) == (0, None)
    assert list(device["customProjectData"]["materialNameMap"].values()) == [
        {"id": 861, "name": asdict(XTOOL_MATERIALS["Black Silicone"])["names"]}
    ]


def test_build_xs_archive_rejects_unknown_material_canvas() -> None:
    project = create_xcs().generate()
    stray = XsCanvasMaterial(canvas_id="missing", material=BASSWOOD)
    with pytest.raises(XcsBuildError, match="Material targets canvas missing"):
        build_xs_archive(project, materials=[stray])


def test_module_laser_merges_with_identical_explicit_laser() -> None:
    explicit = Processing("VECTOR_CUTTING", {"power": 80, "speed": 10, "laser": "60@red"})
    archive = dict(
        entries_of(
            create_xcs("X1", laser_module="MOPA 60W")
            .add_path("M0 0L1 1", 0, 0, 1, 1, processing=CUTTING)
            .add_path("M0 0L1 1", 0, 0, 1, 1, processing=explicit)
            .to_xs_bytes()
        )
    )
    # The module's laser is added before profiles are merged, as in npm.
    profiles = list(archive["profiles.json"]["profiles"].values())
    assert [profile["values"] for profile in profiles] == [
        {"power": 80, "speed": 10, "laser": "60@red"}
    ]
