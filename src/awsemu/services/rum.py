"""AWS CloudWatch RUM (v0.17).

App monitors. Score 90.8%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _app_monitors(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_app_monitors", "AppMonitors")


def names(c: Any) -> list[str]:
    """RUM app monitors by name."""
    return sorted(m.get("Name", "") for m in _app_monitors(c))


def details(port: int, name: str) -> Any:
    """The app monitor by name."""
    c = clients.client("rum", port)
    for m in _app_monitors(c):
        if m.get("Name") == name:
            return m
    raise RuntimeErrorWithHint(f"no RUM app monitor '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:rum:REGION:ACCOUNT:appmonitor/NAME``."""
    if a.kind == "appmonitor" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no RUM app monitor in {full}")


SERVICE = Service(
    name="rum",
    label="CloudWatch RUM app monitors",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("appmonitor", names),
    completions={"appmonitor": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
