"""A catalog of real xTool machine identities.

`XCSGenerator` uses these to write accurate device metadata. Each entry
comes from a real xTool Studio export, never a guess. `device_code` is
only used in `.xs` output.

`device.id` in real exports follows a `<deviceCode>-<n>` pattern
(e.g. `ZY013-1`). `n` looks like a per-unit number, so it is not
stored here; the generator uses `ext_id`.

Some machines report more than one power value (e.g. a dual-module
laser). `default_power` holds only the first.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MachineProfile:
    """One xTool machine.

    Attributes:
        name: Human-readable model name, also the catalog key.
        ext_id: `.xcs` root `extId` and both formats' `device.id`.
        ext_name: `.xcs` root `extName`.
        default_power: Default `device.power`.
        device_code: `.xs` `deviceCode`, e.g. `"ZY013"` for a P2S.
            `None` when unverified.
    """

    name: str
    ext_id: str
    ext_name: str
    default_power: float
    device_code: str | None = None


XTOOL_MACHINES: dict[str, MachineProfile] = {
    profile.name: profile
    for profile in (
        MachineProfile("P2S", "P2S", "P2S", 55, "ZY013"),
        MachineProfile("F2 Ultra UV", "GS009-CLASS-4", "F2 Ultra UV", 5, "GS009-CLASS-4"),
        MachineProfile("S1", "S1", "S1", 40, "MD2"),
        MachineProfile("P3", "P3", "P3", 80, "ZY015"),
        MachineProfile("M2", "JS002", "M2", 10, "JS002"),
        MachineProfile("F2", "GS006", "F2", 5, "GS006"),
        MachineProfile(
            "F2 Ultra (Single)", "GS007-CLASS-4", "F2 Ultra (Single)", 60, "GS007-CLASS-4"
        ),
        MachineProfile("F2 Ultra", "GS004-CLASS-4", "F2 Ultra", 60, "GS004-CLASS-4"),
        MachineProfile("M1 Ultra", "M1Ultra", "M1 Ultra", 20, "ZH009"),
        MachineProfile("F1", "F1", "F1", 10, "MF1"),
        MachineProfile("F1 Lite", "GS005", "F1 Lite", 10, "GS005"),
        MachineProfile("F1 Ultra", "F1Ultra", "F1 Ultra", 20, "GS002"),
        MachineProfile("MetalFab", "HJ003", "MetalFab CNC Cutter", 1200, "HJ003"),
    )
}
"""Known machines, keyed by `MachineProfile.name`."""
