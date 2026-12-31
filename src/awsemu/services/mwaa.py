"""Amazon MWAA (v0.17).

Environments. Score 100%.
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


def _environments(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_environments", "Environments")


def names(c: Any) -> list[str]:
    """MWAA environments by name."""
    return sorted(e.get("Name", "") for e in _environments(c))


def details(port: int, name: str) -> Any:
    """The environment by name."""
    c = clients.client("mwaa", port)
    for e in _environments(c):
        if e.get("Name") == name:
            return e
    raise RuntimeErrorWithHint(f"no MWAA environment '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:airflow:REGION:ACCOUNT:environment/NAME``."""
    if a.kind == "environment" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no MWAA environment in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """MWAA environments by name: created once, never changed or deleted."""
    c = clients.client("mwaa", port)
    for entry in seed.section("mwaa_environments"):
        name = entry["name"]
        try:
            existing = next((e for e in _environments(c) if e.get("Name") == name), None)
            if existing:
                report.add("mwaa environment", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("environment_class"):
                args["EnvironmentClass"] = entry["environment_class"]
            if entry.get("execution_role_arn"):
                args["ExecutionRoleArn"] = entry["execution_role_arn"]
            if entry.get("airflow_version"):
                args["AirflowVersion"] = entry["airflow_version"]
            if entry.get("dag_s3_path"):
                args["DagS3Path"] = entry["dag_s3_path"]
            c.create_environment(**args)
            report.add("mwaa environment", name, "created")
        except Exception as exc:
            report.add("mwaa environment", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``mwaa_environments`` from the emulator."""
    out: list[dict[str, Any]] = []
    for e in _environments(c):
        entry: dict[str, Any] = {"name": e.get("Name", "")}
        if e.get("EnvironmentClass"):
            entry["environment_class"] = e["EnvironmentClass"]
        if e.get("AirflowVersion"):
            entry["airflow_version"] = e["AirflowVersion"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("mwaa", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """MWAA environments are not imported from real accounts."""
    return []


SERVICE = Service(
    name="mwaa",
    arn="airflow",
    label="MWAA environments",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("environment", names),
    completions={"environment": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="mwaa_environments",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
