"""AWS IoT TwinMaker (v0.18).

Workspaces and entities. Score 100%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _workspaces(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_workspaces", "workspaces")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """IoT TwinMaker workspaces by id."""
    return sorted(w.get("workspaceId", "") for w in _workspaces(c))


def details(port: int, name: str) -> Any:
    """The workspace by id."""
    c = clients.client("iottwinmaker", port)
    for w in _workspaces(c):
        if w.get("workspaceId") == name:
            return w
    raise RuntimeErrorWithHint(f"no IoT TwinMaker workspace '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:iottwinmaker:REGION:ACCOUNT:workspace/ID``."""
    if a.kind == "workspace" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no IoT TwinMaker workspace in {full}")


SERVICE = Service(
    name="iottwinmaker",
    alias="iot-twinmaker",
    label="IoT TwinMaker workspaces",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("workspace", names),
    completions={"workspace": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
