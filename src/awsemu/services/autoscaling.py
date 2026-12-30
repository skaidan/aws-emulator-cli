"""AWS Auto Scaling (v0.17).

Auto Scaling groups, launch configurations and scaling policies.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Auto Scaling groups by name: created once, never changed or deleted."""
    c = clients.client("autoscaling", port)
    for entry in seed.section("autoscaling_groups"):
        name = entry["name"]
        try:
            existing = next((g for g in _auto_scaling_groups(c) if g.get("AutoScalingGroupName") == name), None)
            if existing:
                report.add("autoscaling group", name, "unchanged")
                continue
            args: dict[str, Any] = {"AutoScalingGroupName": name}
            if entry.get("launch_configuration_name"):
                args["LaunchConfigurationName"] = entry["launch_configuration_name"]
            if entry.get("launch_template"):
                args["LaunchTemplate"] = entry["launch_template"]
            if entry.get("mixed_instances_policy"):
                args["MixedInstancesPolicy"] = entry["mixed_instances_policy"]
            if entry.get("min_size") is not None:
                args["MinSize"] = entry["min_size"]
            if entry.get("max_size") is not None:
                args["MaxSize"] = entry["max_size"]
            if entry.get("desired_capacity") is not None:
                args["DesiredCapacity"] = entry["desired_capacity"]
            if entry.get("availability_zones"):
                args["AvailabilityZones"] = entry["availability_zones"]
            if entry.get("vpc_zone_identifier"):
                args["VPCZoneIdentifier"] = entry["vpc_zone_identifier"]
            if entry.get("health_check_type"):
                args["HealthCheckType"] = entry["health_check_type"]
            if entry.get("health_check_grace_period") is not None:
                args["HealthCheckGracePeriod"] = entry["health_check_grace_period"]
            if entry.get("service_linked_role_arn"):
                args["ServiceLinkedRoleArn"] = entry["service_linked_role_arn"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_auto_scaling_group(**args)
            report.add("autoscaling group", name, "created")
        except Exception as exc:
            report.add("autoscaling group", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``autoscaling_groups`` from the emulator."""
    out: list[dict[str, Any]] = []
    for g in _auto_scaling_groups(c):
        entry: dict[str, Any] = {"name": g.get("AutoScalingGroupName", "")}
        if g.get("LaunchConfigurationName"):
            entry["launch_configuration_name"] = g["LaunchConfigurationName"]
        if g.get("LaunchTemplate"):
            entry["launch_template"] = g["LaunchTemplate"]
        if g.get("MixedInstancesPolicy"):
            entry["mixed_instances_policy"] = g["MixedInstancesPolicy"]
        if g.get("MinSize") is not None:
            entry["min_size"] = g["MinSize"]
        if g.get("MaxSize") is not None:
            entry["max_size"] = g["MaxSize"]
        if g.get("DesiredCapacity") is not None:
            entry["desired_capacity"] = g["DesiredCapacity"]
        if g.get("AvailabilityZones"):
            entry["availability_zones"] = g["AvailabilityZones"]
        if g.get("VPCZoneIdentifier"):
            entry["vpc_zone_identifier"] = g["VPCZoneIdentifier"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("autoscaling", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Auto Scaling groups are not imported from real accounts."""
    return []


SERVICE = Service(
    name="autoscaling",
    label="Auto Scaling groups",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("autoScalingGroup", names),
    completions={"autoScalingGroup": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="autoscaling_groups",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
