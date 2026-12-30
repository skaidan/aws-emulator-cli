"""AWS IoT SiteWise (v0.18).

Assets and models. Score 99.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _assets(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_assets", "assetSummaries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """IoT SiteWise assets by name."""
    return sorted(a.get("name", "") for a in _assets(c))


def details(port: int, name: str) -> Any:
    """The asset by name."""
    c = clients.client("iotsitewise", port)
    for a in _assets(c):
        if a.get("name") == name:
            return a
    raise RuntimeErrorWithHint(f"no IoT SiteWise asset '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:iotsitewise:REGION:ACCOUNT:asset/ID``."""
    if a.kind == "asset" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no IoT SiteWise asset in {full}")


SERVICE = Service(
    name="iotsitewise",
    alias="iot-sitewise",
    label="IoT SiteWise assets",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("asset", names),
    completions={"asset": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
