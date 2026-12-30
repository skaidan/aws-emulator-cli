"""Amazon EC2 networking (v0.17).

VPCs, subnets, security groups and endpoints in seeds, because Terraform and CDK
projects create them before anything else. Instances only in overview; the low
score goes into check.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def _vpcs(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_vpcs", "Vpcs")


def _subnets(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_subnets", "Subnets")


def _security_groups(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_security_groups", "SecurityGroups")


def names(c: Any) -> list[str]:
    """EC2 VPCs, subnets and security groups."""
    pairs: list[tuple[str, str]] = []
    for v in _vpcs(c):
        pairs.append((v.get("VpcId", ""), v.get("VpcId", "")))
    for s in _subnets(c):
        pairs.append((s.get("SubnetId", ""), s.get("SubnetId", "")))
    for g in _security_groups(c):
        pairs.append((g.get("GroupId", ""), g.get("GroupId", "")))
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The VPC, subnet or security group by id."""
    c = clients.client("ec2", port)
    for v in _vpcs(c):
        if v.get("VpcId") == name:
            return v
    for s in _subnets(c):
        if s.get("SubnetId") == name:
            return s
    for g in _security_groups(c):
        if g.get("GroupId") == name:
            return g
    raise RuntimeErrorWithHint(f"no EC2 resource '{name}'", "List them with 'awsemu ec2 ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:ec2:REGION:ACCOUNT:vpc/ID`` or subnet/security-group."""
    if a.kind in ("vpc", "subnet", "security-group") and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no EC2 resource in {full}", "Use arn:aws:ec2:REGION:ACCOUNT:vpc/ID.")


SERVICE = Service(
    name="ec2",
    label="EC2 VPCs, subnets and security groups",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("vpc", names),
    completions={"vpc": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
