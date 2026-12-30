"""AWS Bedrock Data Automation (v0.18).

Projects. Score 100%.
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


def _projects(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_data_automation_projects", "dataAutomationProjectSummaries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Bedrock Data Automation projects by name."""
    return sorted(p.get("dataAutomationProjectName", "") for p in _projects(c))


def details(port: int, name: str) -> Any:
    """The project by name."""
    c = clients.client("bedrock-agentcore", port)
    for p in _projects(c):
        if p.get("dataAutomationProjectName") == name:
            return p
    raise RuntimeErrorWithHint(f"no Bedrock Data Automation project '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:bedrock-agentcore:REGION:ACCOUNT:data-automation-project/NAME``."""
    if a.kind == "data-automation-project" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Bedrock Data Automation project in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Bedrock Data Automation projects by name: created once, never changed or deleted."""
    c = clients.client("bedrock-agentcore", port)
    for entry in seed.section("bedrock_data_automation_projects"):
        name = entry["name"]
        try:
            existing = next((p for p in _projects(c) if p.get("dataAutomationProjectName") == name), None)
            if existing:
                report.add("bedrock data automation project", name, "unchanged")
                continue
            args: dict[str, Any] = {"dataAutomationProjectName": name}
            if entry.get("description"):
                args["description"] = entry["description"]
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_data_automation_project(**args)
            report.add("bedrock data automation project", name, "created")
        except Exception as exc:
            report.add("bedrock data automation project", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``bedrock_data_automation_projects`` from the emulator."""
    out: list[dict[str, Any]] = []
    for p in _projects(c):
        entry: dict[str, Any] = {"name": p.get("dataAutomationProjectName", "")}
        if p.get("description"):
            entry["description"] = p["description"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("bedrock-agentcore", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Bedrock Data Automation projects are not imported from real accounts."""
    return []


SERVICE = Service(
    name="bedrock-agentcore",
    alias="bedrock-data-automation",
    label="Bedrock Data Automation projects",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("data-automation-project", names),
    completions={"data-automation-project": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="bedrock_data_automation_projects",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
