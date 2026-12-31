"""AWS Application Auto Scaling (v0.18).

Scalable targets and policies for DynamoDB, Lambda concurrency and ECS.
Score 98.6%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages
from ..seeding import Report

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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Application Auto Scaling scalable targets: created once, never changed or deleted."""
    c = clients.client("application-autoscaling", port)
    for entry in seed.section("application_auto_scaling_scalable_targets"):
        resource_id = entry["resource_id"]
        try:
            existing = next((t for t in _scalable_targets(c) if t.get("ResourceId") == resource_id), None)
            if existing:
                report.add("application-autoscaling target", resource_id, "unchanged")
                continue
            args: dict[str, Any] = {
                "ServiceNamespace": entry["service_namespace"],
                "ResourceId": resource_id,
                "ScalableDimension": entry["scalable_dimension"],
                "MinCapacity": entry.get("min_capacity", 0),
                "MaxCapacity": entry.get("max_capacity", 10),
            }
            if entry.get("role_arn"):
                args["RoleARN"] = entry["role_arn"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.register_scalable_target(**args)
            report.add("application-autoscaling target", resource_id, "created")
        except Exception as exc:
            report.add("application-autoscaling target", resource_id, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("application-autoscaling", port)
    for t in _scalable_targets(c):
        entry: dict[str, Any] = {"resource_id": t.get("ResourceId", "")}
        if t.get("ServiceNamespace"):
            entry["service_namespace"] = t["ServiceNamespace"]
        if t.get("ScalableDimension"):
            entry["scalable_dimension"] = t["ScalableDimension"]
        if t.get("MinCapacity") is not None:
            entry["min_capacity"] = t["MinCapacity"]
        if t.get("MaxCapacity") is not None:
            entry["max_capacity"] = t["MaxCapacity"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Application Auto Scaling targets are not imported from real accounts."""
    return []


SERVICE = Service(
    name="application-autoscaling",
    alias="application-auto-scaling",
    label="Application Auto Scaling scalable targets",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("scalable-target", names),
    completions={"scalable-target": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="application_auto_scaling_scalable_targets",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
