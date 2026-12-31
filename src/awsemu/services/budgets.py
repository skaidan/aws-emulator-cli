"""AWS Budgets (v0.17).

Budgets. Score 94.4%.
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


def _budgets(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "describe_budgets", "Budgets", AccountId="000000000000")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Budgets by name."""
    return sorted(b.get("BudgetName", "") for b in _budgets(c))


def details(port: int, name: str) -> Any:
    """The budget by name."""
    c = clients.client("budgets", port)
    for b in _budgets(c):
        if b.get("BudgetName") == name:
            return b
    raise RuntimeErrorWithHint(f"no Budget '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:budgets:REGION:ACCOUNT:budget/NAME``."""
    if a.kind == "budget" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Budget in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Budgets: created once, never changed or deleted."""
    c = clients.client("budgets", port)
    for entry in seed.section("budgets_budgets"):
        name = entry["name"]
        try:
            existing = next((b for b in _budgets(c) if b.get("BudgetName") == name), None)
            if existing:
                report.add("budgets budget", name, "unchanged")
                continue
            args: dict[str, Any] = {"AccountId": "000000000000", "Budget": {"BudgetName": name}}
            if entry.get("budget_limit"):
                args["Budget"]["BudgetLimit"] = entry["budget_limit"]
            if entry.get("time_unit"):
                args["Budget"]["TimeUnit"] = entry["time_unit"]
            if entry.get("budget_type"):
                args["Budget"]["BudgetType"] = entry["budget_type"]
            if entry.get("cost_filters"):
                args["Budget"]["CostFilters"] = entry["cost_filters"]
            if entry.get("notifications"):
                args["NotificationsWithSubscribers"] = entry["notifications"]
            if entry.get("tags"):
                args["Budget"]["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_budget(**args)
            report.add("budgets budget", name, "created")
        except Exception as exc:
            report.add("budgets budget", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("budgets", port)
    for b in _budgets(c):
        entry: dict[str, Any] = {"name": b.get("BudgetName", "")}
        if b.get("BudgetLimit"):
            entry["budget_limit"] = b["BudgetLimit"]
        if b.get("TimeUnit"):
            entry["time_unit"] = b["TimeUnit"]
        if b.get("BudgetType"):
            entry["budget_type"] = b["BudgetType"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Budgets are not imported from real accounts."""
    return []


SERVICE = Service(
    name="budgets",
    label="Budgets",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("budget", names),
    completions={"budget": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="budgets_budgets",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
