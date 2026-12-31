"""AWS Managed Service for Apache Flink (v0.17).

Applications. Score 96.9%.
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


def _applications(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_applications", "ApplicationSummaries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Flink applications by name."""
    return sorted(a.get("ApplicationName", "") for a in _applications(c))


def details(port: int, name: str) -> Any:
    """The application by name."""
    c = clients.client("kinesisanalyticsv2", port)
    for a in _applications(c):
        if a.get("ApplicationName") == name:
            return a
    raise RuntimeErrorWithHint(f"no Managed Flink application '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:kinesisanalytics:REGION:ACCOUNT:application/NAME``."""
    if a.kind == "application" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Managed Flink application in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Managed Flink applications: created once, never changed or deleted."""
    c = clients.client("kinesisanalyticsv2", port)
    for entry in seed.section("managed_flink_applications"):
        name = entry["name"]
        try:
            existing = next((a for a in _applications(c) if a.get("ApplicationName") == name), None)
            if existing:
                report.add("managed-flink application", name, "unchanged")
                continue
            args: dict[str, Any] = {"ApplicationName": name, "RuntimeEnvironment": entry.get("runtime_environment", "FLINK-1_18")}
            if entry.get("service_execution_role"):
                args["ServiceExecutionRole"] = entry["service_execution_role"]
            if entry.get("application_configuration"):
                args["ApplicationConfiguration"] = entry["application_configuration"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_application(**args)
            report.add("managed-flink application", name, "created")
        except Exception as exc:
            report.add("managed-flink application", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("kinesisanalyticsv2", port)
    for a in _applications(c):
        entry: dict[str, Any] = {"name": a.get("ApplicationName", "")}
        if a.get("RuntimeEnvironment"):
            entry["runtime_environment"] = a["RuntimeEnvironment"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Managed Flink applications are not imported from real accounts."""
    return []


SERVICE = Service(
    name="kinesisanalyticsv2",
    alias="managed-flink",
    arn="kinesisanalytics",
    label="Managed Flink applications",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("application", names),
    completions={"application": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="managed_flink_applications",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
