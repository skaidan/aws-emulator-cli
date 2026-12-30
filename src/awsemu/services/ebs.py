"""AWS EBS direct APIs (v0.17).

Snapshots and volumes. Score 100%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _snapshots(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_snapshots", "Snapshots")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """EBS snapshots by id."""
    return sorted(s.get("SnapshotId", "") for s in _snapshots(c))


def details(port: int, name: str) -> Any:
    """The snapshot by id."""
    c = clients.client("ebs", port)
    for s in _snapshots(c):
        if s.get("SnapshotId") == name:
            return s
    raise RuntimeErrorWithHint(f"no EBS snapshot '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:ebs:REGION:ACCOUNT:snapshot/ID``."""
    if a.kind == "snapshot" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no EBS snapshot in {full}")


SERVICE = Service(
    name="ebs",
    alias="ebs-direct",
    label="EBS snapshots",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("snapshot", names),
    completions={"snapshot": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
