"""Amazon EC2 networking (v0.17).

VPCs, subnets, security groups and endpoints in seeds, because Terraform and CDK
projects create them before anything else. Instances only in overview; the low
score goes into check.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """EC2 VPCs, subnets and security groups by id: created once, never changed or deleted."""
    c = clients.client("ec2", port)
    for entry in seed.section("ec2_vpcs"):
        vpc_id = entry["vpc_id"]
        try:
            existing = next((v for v in _vpcs(c) if v.get("VpcId") == vpc_id), None)
            if existing:
                report.add("ec2 vpc", vpc_id, "unchanged")
                continue
            args: dict[str, Any] = {"CidrBlock": entry["cidr_block"]}
            if entry.get("instance_tenancy"):
                args["InstanceTenancy"] = entry["instance_tenancy"]
            if entry.get("enable_dns_support") is not None:
                args["EnableDnsSupport"] = entry["enable_dns_support"]
            if entry.get("enable_dns_hostnames") is not None:
                args["EnableDnsHostnames"] = entry["enable_dns_hostnames"]
            if entry.get("tags"):
                args["TagSpecifications"] = [
                    {"ResourceType": "vpc", "Tags": [{"Key": k, "Value": v} for k, v in entry["tags"].items()]}
                ]
            c.create_vpc(**args)
            report.add("ec2 vpc", vpc_id, "created")
        except Exception as exc:
            report.add("ec2 vpc", vpc_id, "failed", clients.describe_error(exc))

    for entry in seed.section("ec2_subnets"):
        subnet_id = entry["subnet_id"]
        try:
            existing = next((s for s in _subnets(c) if s.get("SubnetId") == subnet_id), None)
            if existing:
                report.add("ec2 subnet", subnet_id, "unchanged")
                continue
            args: dict[str, Any] = {"SubnetId": subnet_id}
            if entry.get("vpc_id"):
                args["VpcId"] = entry["vpc_id"]
            if entry.get("cidr_block"):
                args["CidrBlock"] = entry["cidr_block"]
            if entry.get("availability_zone"):
                args["AvailabilityZone"] = entry["availability_zone"]
            if entry.get("availability_zone_id"):
                args["AvailabilityZoneId"] = entry["availability_zone_id"]
            if entry.get("map_public_ip_on_launch") is not None:
                args["MapPublicIpOnLaunch"] = entry["map_public_ip_on_launch"]
            if entry.get("tags"):
                args["TagSpecifications"] = [
                    {"ResourceType": "subnet", "Tags": [{"Key": k, "Value": v} for k, v in entry["tags"].items()]}
                ]
            c.create_subnet(**args)
            report.add("ec2 subnet", subnet_id, "created")
        except Exception as exc:
            report.add("ec2 subnet", subnet_id, "failed", clients.describe_error(exc))

    for entry in seed.section("ec2_security_groups"):
        sg_id = entry["group_id"]
        try:
            existing = next((g for g in _security_groups(c) if g.get("GroupId") == sg_id), None)
            if existing:
                report.add("ec2 security group", sg_id, "unchanged")
                continue
            args: dict[str, Any] = {"GroupId": sg_id}
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("vpc_id"):
                args["VpcId"] = entry["vpc_id"]
            if entry.get("tags"):
                args["TagSpecifications"] = [
                    {"ResourceType": "security-group", "Tags": [{"Key": k, "Value": v} for k, v in entry["tags"].items()]}
                ]
            c.create_security_group(**args)
            report.add("ec2 security group", sg_id, "created")
        except Exception as exc:
            report.add("ec2 security group", sg_id, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``ec2_vpcs``, ``ec2_subnets``, ``ec2_security_groups`` from the emulator."""
    out: list[dict[str, Any]] = []
    for v in _vpcs(c):
        entry: dict[str, Any] = {"vpc_id": v.get("VpcId", "")}
        if v.get("CidrBlock"):
            entry["cidr_block"] = v["CidrBlock"]
        if v.get("InstanceTenancy"):
            entry["instance_tenancy"] = v["InstanceTenancy"]
        if v.get("EnableDnsSupport") is not None:
            entry["enable_dns_support"] = v["EnableDnsSupport"]
        if v.get("EnableDnsHostnames") is not None:
            entry["enable_dns_hostnames"] = v["EnableDnsHostnames"]
        out.append(entry)
    for s in _subnets(c):
        entry: dict[str, Any] = {"subnet_id": s.get("SubnetId", "")}
        if s.get("VpcId"):
            entry["vpc_id"] = s["VpcId"]
        if s.get("CidrBlock"):
            entry["cidr_block"] = s["CidrBlock"]
        if s.get("AvailabilityZone"):
            entry["availability_zone"] = s["AvailabilityZone"]
        if s.get("MapPublicIpOnLaunch") is not None:
            entry["map_public_ip_on_launch"] = s["MapPublicIpOnLaunch"]
        out.append(entry)
    for g in _security_groups(c):
        entry: dict[str, Any] = {"group_id": g.get("GroupId", "")}
        if g.get("Description"):
            entry["description"] = g["Description"]
        if g.get("VpcId"):
            entry["vpc_id"] = g["VpcId"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("ec2", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """EC2 resources are not imported from real accounts."""
    return []


SERVICE = Service(
    name="ec2",
    label="EC2 VPCs, subnets and security groups",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("vpc", names),
    completions={"vpc": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="ec2_vpcs",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
