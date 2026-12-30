"""Amazon Personalize runtime (v0.18).

Campaigns. Score 100%.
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


def _campaigns(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_campaigns", "campaigns")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Personalize campaigns by name."""
    return sorted(c.get("name", "") for c in _campaigns(c))


def details(port: int, name: str) -> Any:
    """The campaign by name."""
    c = clients.client("personalize", port)
    for c_ in _campaigns(c):
        if c_.get("name") == name:
            return c_
    raise RuntimeErrorWithHint(f"no Personalize campaign '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:personalize:REGION:ACCOUNT:campaign/NAME``."""
    if a.kind == "campaign" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Personalize campaign in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Personalize campaigns by name: created once, never changed or deleted."""
    c = clients.client("personalize", port)
    for entry in seed.section("personalize_runtime_campaigns"):
        name = entry["name"]
        try:
            existing = next((c_ for c_ in _campaigns(c) if c_.get("name") == name), None)
            if existing:
                report.add("personalize campaign", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("solution_arn"):
                args["solutionArn"] = entry["solution_arn"]
            if entry.get("min_provisioned_tps") is not None:
                args["minProvisionedTPS"] = entry["min_provisioned_tps"]
            if entry.get("campaign_config"):
                args["campaignConfig"] = entry["campaign_config"]
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_campaign(**args)
            report.add("personalize campaign", name, "created")
        except Exception as exc:
            report.add("personalize campaign", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``personalize_runtime_campaigns`` from the emulator."""
    out: list[dict[str, Any]] = []
    for c_ in _campaigns(c):
        entry: dict[str, Any] = {"name": c_.get("name", "")}
        if c_.get("solutionArn"):
            entry["solution_arn"] = c_["solutionArn"]
        if c_.get("status"):
            entry["status"] = c_["status"]
        if c_.get("minProvisionedTPS") is not None:
            entry["min_provisioned_tps"] = c_["minProvisionedTPS"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("personalize", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Personalize campaigns are not imported from real accounts."""
    return []


SERVICE = Service(
    name="personalize",
    alias="personalize-runtime",
    label="Personalize runtime campaigns",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("campaign", names),
    completions={"campaign": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="personalize_runtime_campaigns",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
