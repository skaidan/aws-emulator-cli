"""AWS Greengrass v2 (v0.18).

Core devices. Score 97.5%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _core_devices(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_core_devices", "coreDevices")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Greengrass v2 core devices by name."""
    return sorted(d.get("coreDeviceThingName", "") for d in _core_devices(c))


def details(port: int, name: str) -> Any:
    """The core device by name."""
    c = clients.client("greengrassv2", port)
    for d in _core_devices(c):
        if d.get("coreDeviceThingName") == name:
            return d
    raise RuntimeErrorWithHint(f"no Greengrass v2 core device '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:greengrass:REGION:ACCOUNT:coreDevices/NAME``."""
    if a.kind == "coreDevices" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Greengrass v2 core device in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Greengrass v2 core devices by name: created once, never changed or deleted."""
    c = clients.client("greengrassv2", port)
    for entry in seed.section("greengrass_v2_core_devices"):
        name = entry["name"]
        try:
            existing = next((d for d in _core_devices(c) if d.get("coreDeviceThingName") == name), None)
            if existing:
                report.add("greengrass v2 core device", name, "unchanged")
                continue
            args: dict[str, Any] = {"coreDeviceThingName": name}
            if entry.get("thing_group_name"):
                args["thingGroupName"] = entry["thing_group_name"]
            if entry.get("deployment_configuration"):
                args["deploymentConfiguration"] = entry["deployment_configuration"]
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_core_device(**args)
            report.add("greengrass v2 core device", name, "created")
        except Exception as exc:
            report.add("greengrass v2 core device", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``greengrass_v2_core_devices`` from the emulator."""
    out: list[dict[str, Any]] = []
    for d in _core_devices(c):
        entry: dict[str, Any] = {"name": d.get("coreDeviceThingName", "")}
        if d.get("coreDeviceThingArn"):
            entry["core_device_thing_arn"] = d["coreDeviceThingArn"]
        if d.get("status"):
            entry["status"] = d["status"]
        if d.get("statusDetails"):
            entry["status_details"] = d["statusDetails"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("greengrassv2", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Greengrass v2 core devices are not imported from real accounts."""
    return []


SERVICE = Service(
    name="greengrassv2",
    alias="greengrass-v2",
    arn="greengrass",
    label="Greengrass v2 core devices",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("core-device", names),
    completions={"core-device": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="greengrass_v2_core_devices",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
