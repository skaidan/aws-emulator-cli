"""AWS Elastic Load Balancing v2 (v0.17).

Load balancers, target groups and listeners. Overview/describe and seeds.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def _load_balancers(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_load_balancers", "LoadBalancers")


def _target_groups(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_target_groups", "TargetGroups")


def names(c: Any) -> list[str]:
    """ELBv2 load balancers and target groups."""
    pairs: list[tuple[str, str]] = []
    for lb in _load_balancers(c):
        pairs.append((lb.get("LoadBalancerName", ""), lb.get("LoadBalancerArn", "")))
    for tg in _target_groups(c):
        pairs.append((tg.get("TargetGroupName", ""), tg.get("TargetGroupArn", "")))
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The load balancer or target group by name/ARN."""
    c = clients.client("elasticloadbalancingv2", port)
    for lb in _load_balancers(c):
        if lb.get("LoadBalancerName") == name or lb.get("LoadBalancerArn") == name:
            return lb
    for tg in _target_groups(c):
        if tg.get("TargetGroupName") == name or tg.get("TargetGroupArn") == name:
            return tg
    raise RuntimeErrorWithHint(f"no ELBv2 resource '{name}'", "List them with 'awsemu elbv2 ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:elasticloadbalancing:REGION:ACCOUNT:loadbalancer/NAME`` or targetgroup."""
    if a.kind in ("loadbalancer", "targetgroup") and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no ELBv2 resource in {full}")


SERVICE = Service(
    name="elasticloadbalancingv2",
    alias="elbv2",
    label="ELBv2 load balancers and target groups",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("loadbalancer", names),
    completions={"loadbalancer": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
