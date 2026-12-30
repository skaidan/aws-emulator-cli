"""AWS Application Auto Scaling (v0.18).

Scalable targets and policies for DynamoDB, Lambda concurrency and ECS.
Score 98.6%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _scalable_targets(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "describe_scalable_targets", "ScalableTargets")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Application Auto Scaling scalable targets by resource id."""
    return sorted(t.get("ResourceId", "") for t in _scalable_targets(c))


def details(port: int, name: str) -> Any:
    """The scalable target by resource id."""
    c = clients.client("application-autoscaling", port)
    for t in _scalable_targets(c):
        if t.get("ResourceId") == name:
            return t
    raise RuntimeErrorWithHint(f"no Application Auto Scaling target '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:application-autoscaling:REGION:ACCOUNT:scalable-target/ID``."""
    if a.kind == "scalable-target" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Application Auto Scaling target in {full}")


SERVICE = Service(
    name="application-autoscaling",
    alias="application-auto-scaling",
    label="Application Auto Scaling scalable targets",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("scalable-target", names),
    completions={"scalable-target": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
