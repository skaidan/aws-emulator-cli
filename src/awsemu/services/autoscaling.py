"""AWS Auto Scaling (v0.17).

Auto Scaling groups, launch configurations and scaling policies.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _auto_scaling_groups(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_auto_scaling_groups", "AutoScalingGroups")


def names(c: Any) -> list[str]:
    """Auto Scaling groups by name."""
    return sorted(g.get("AutoScalingGroupName", "") for g in _auto_scaling_groups(c))


def details(port: int, name: str) -> Any:
    """The Auto Scaling group by name."""
    c = clients.client("autoscaling", port)
    for g in _auto_scaling_groups(c):
        if g.get("AutoScalingGroupName") == name:
            return g
    raise RuntimeErrorWithHint(f"no Auto Scaling group '{name}'", "List them with 'awsemu autoscaling ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:autoscaling:REGION:ACCOUNT:autoScalingGroup:NAME``."""
    if a.kind == "autoScalingGroup" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Auto Scaling resource in {full}")


SERVICE = Service(
    name="autoscaling",
    label="Auto Scaling groups",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("autoScalingGroup", names),
    completions={"autoScalingGroup": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
