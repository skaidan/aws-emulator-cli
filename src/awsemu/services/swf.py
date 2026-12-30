"""AWS SWF (Simple Workflow Service) (v0.18).

Domains. Score 94.7%.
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


def _domains(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_domains", "domainInfos")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """SWF domains by name."""
    return sorted(d.get("name", "") for d in _domains(c))


def details(port: int, name: str) -> Any:
    """The domain by name."""
    c = clients.client("swf", port)
    try:
        return c.describe_domain(name=name)["domainInfo"]
    except Exception:
        raise RuntimeErrorWithHint(f"no SWF domain '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:swf:REGION:ACCOUNT:domain/NAME``."""
    if a.kind == "domain" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no SWF domain in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """SWF domains by name: created once, never changed or deleted."""
    c = clients.client("swf", port)
    for entry in seed.section("swf_domains"):
        name = entry["name"]
        try:
            existing = next((d for d in _domains(c) if d.get("name") == name), None)
            if existing:
                report.add("swf domain", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("workflow_execution_retention_period_in_days") is not None:
                args["workflowExecutionRetentionPeriodInDays"] = str(entry["workflow_execution_retention_period_in_days"])
            if entry.get("description"):
                args["description"] = entry["description"]
            c.register_domain(**args)
            report.add("swf domain", name, "created")
        except Exception as exc:
            report.add("swf domain", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``swf_domains`` from the emulator."""
    out: list[dict[str, Any]] = []
    for d in _domains(c):
        entry: dict[str, Any] = {"name": d.get("name", "")}
        if d.get("status"):
            entry["status"] = d["status"]
        if d.get("description"):
            entry["description"] = d["description"]
        if d.get("arn"):
            entry["arn"] = d["arn"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("swf", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """SWF domains are not imported from real accounts."""
    return []


SERVICE = Service(
    name="swf",
    label="SWF domains",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("domain", names),
    completions={"domain": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="swf_domains",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
