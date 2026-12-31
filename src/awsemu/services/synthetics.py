"""Amazon CloudWatch Synthetics (v0.17).

Canaries. Score 87.1%.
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


def _canaries(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_canaries", "Canaries")


def names(c: Any) -> list[str]:
    """Synthetics canaries by name."""
    return sorted(canary.get("Name", "") for canary in _canaries(c))


def details(port: int, name: str) -> Any:
    """The canary by name."""
    c = clients.client("synthetics", port)
    for canary in _canaries(c):
        if canary.get("Name") == name:
            return canary
    raise RuntimeErrorWithHint(f"no Synthetics canary '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:synthetics:REGION:ACCOUNT:canary/NAME``."""
    if a.kind == "canary" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Synthetics canary in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Synthetics canaries: created once, never changed or deleted."""
    c = clients.client("synthetics", port)
    for entry in seed.section("synthetics_canaries"):
        name = entry["name"]
        try:
            existing = next((cn for cn in _canaries(c) if cn.get("Name") == name), None)
            if existing:
                report.add("synthetics canary", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name, "Code": entry.get("code", {})}
            if entry.get("execution_role_arn"):
                args["ExecutionRoleArn"] = entry["execution_role_arn"]
            if entry.get("schedule"):
                args["Schedule"] = entry["schedule"]
            if entry.get("run_config"):
                args["RunConfig"] = entry["run_config"]
            if entry.get("success_retention_period"):
                args["SuccessRetentionPeriodInDays"] = entry["success_retention_period"]
            if entry.get("failure_retention_period"):
                args["FailureRetentionPeriodInDays"] = entry["failure_retention_period"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_canary(**args)
            report.add("synthetics canary", name, "created")
        except Exception as exc:
            report.add("synthetics canary", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("synthetics", port)
    for canary in _canaries(c):
        entry: dict[str, Any] = {"name": canary.get("Name", "")}
        if canary.get("ExecutionRoleArn"):
            entry["execution_role_arn"] = canary["ExecutionRoleArn"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Synthetics canaries are not imported from real accounts."""
    return []


SERVICE = Service(
    name="synthetics",
    label="CloudWatch Synthetics canaries",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("canary", names),
    completions={"canary": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="synthetics_canaries",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
