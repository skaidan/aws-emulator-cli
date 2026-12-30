"""AWS Greengrass v2 (v0.18).

Core devices and deployments. Score 97.5%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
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


SERVICE = Service(
    name="greengrassv2",
    alias="greengrass-v2",
    label="Greengrass v2 core devices",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("core-device", names),
    completions={"core-device": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
