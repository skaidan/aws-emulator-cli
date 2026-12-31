"""AWS Elastic Load Balancing v2 (v0.17).

Load balancers, target groups and listeners. Overview/describe and seeds.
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """ELBv2 load balancers and target groups by name/ARN: created once, never changed or deleted."""
    c = clients.client("elasticloadbalancingv2", port)
    for entry in seed.section("elbv2_load_balancers"):
        name = entry["name"]
        try:
            existing = next((lb for lb in _load_balancers(c) if lb.get("LoadBalancerName") == name), None)
            if existing:
                report.add("elbv2 load balancer", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("subnets"):
                args["Subnets"] = entry["subnets"]
            if entry.get("security_groups"):
                args["SecurityGroups"] = entry["security_groups"]
            if entry.get("scheme"):
                args["Scheme"] = entry["scheme"]
            if entry.get("type"):
                args["Type"] = entry["type"]
            if entry.get("ip_address_type"):
                args["IpAddressType"] = entry["ip_address_type"]
            c.create_load_balancer(**args)
            report.add("elbv2 load balancer", name, "created")
        except Exception as exc:
            report.add("elbv2 load balancer", name, "failed", clients.describe_error(exc))

    for entry in seed.section("elbv2_target_groups"):
        name = entry["name"]
        try:
            existing = next((tg for tg in _target_groups(c) if tg.get("TargetGroupName") == name), None)
            if existing:
                report.add("elbv2 target group", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("protocol"):
                args["Protocol"] = entry["protocol"]
            if entry.get("port"):
                args["Port"] = entry["port"]
            if entry.get("vpc_id"):
                args["VpcId"] = entry["vpc_id"]
            if entry.get("health_check_path"):
                args["HealthCheckPath"] = entry["health_check_path"]
            if entry.get("healthy_threshold_count") is not None:
                args["HealthyThresholdCount"] = entry["healthy_threshold_count"]
            if entry.get("unhealthy_threshold_count") is not None:
                args["UnhealthyThresholdCount"] = entry["unhealthy_threshold_count"]
            if entry.get("matcher"):
                args["Matcher"] = entry["matcher"]
            c.create_target_group(**args)
            report.add("elbv2 target group", name, "created")
        except Exception as exc:
            report.add("elbv2 target group", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``elbv2_load_balancers`` and ``elbv2_target_groups`` from the emulator."""
    out: list[dict[str, Any]] = []
    for lb in _load_balancers(c):
        entry: dict[str, Any] = {"name": lb.get("LoadBalancerName", "")}
        if lb.get("LoadBalancerArn"):
            entry["arn"] = lb["LoadBalancerArn"]
        if lb.get("Scheme"):
            entry["scheme"] = lb["Scheme"]
        if lb.get("Type"):
            entry["type"] = lb["Type"]
        out.append(entry)
    for tg in _target_groups(c):
        entry: dict[str, Any] = {"name": tg.get("TargetGroupName", "")}
        if tg.get("TargetGroupArn"):
            entry["arn"] = tg["TargetGroupArn"]
        if tg.get("Protocol"):
            entry["protocol"] = tg["Protocol"]
        if tg.get("Port"):
            entry["port"] = tg["Port"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("elasticloadbalancingv2", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """ELBv2 load balancers and target groups are not imported from real accounts."""
    return []


SERVICE = Service(
    name="elasticloadbalancingv2",
    alias="elbv2",
    arn="elasticloadbalancing",
    label="ELBv2 load balancers and target groups",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("loadbalancer", names),
    completions={"loadbalancer": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="elbv2_load_balancers",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
