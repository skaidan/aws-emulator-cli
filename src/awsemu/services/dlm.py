"""AWS Data Lifecycle Manager (v0.17).

Lifecycle policies. Score 97.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _policies(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "get_lifecycle_policies", "Policies")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """DLM policies by id."""
    return sorted(p.get("PolicyId", "") for p in _policies(c))


def details(port: int, name: str) -> Any:
    """The policy by id."""
    c = clients.client("dlm", port)
    for p in _policies(c):
        if p.get("PolicyId") == name:
            return p
    raise RuntimeErrorWithHint(f"no DLM policy '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:dlm:REGION:ACCOUNT:policy/ID``."""
    if a.kind == "policy" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no DLM policy in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """DLM lifecycle policies by id: created once, never changed or deleted."""
    c = clients.client("dlm", port)
    for entry in seed.section("dlm_policies"):
        name = entry["policy_id"]
        try:
            existing = next((p for p in _policies(c) if p.get("PolicyId") == name), None)
            if existing:
                report.add("dlm policy", name, "unchanged")
                continue
            args: dict[str, Any] = {"PolicyId": name}
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("state"):
                args["State"] = entry["state"]
            if entry.get("execution_role_arn"):
                args["ExecutionRoleArn"] = entry["execution_role_arn"]
            if entry.get("policy_details"):
                args["PolicyDetails"] = entry["policy_details"]
            c.create_lifecycle_policy(**args)
            report.add("dlm policy", name, "created")
        except Exception as exc:
            report.add("dlm policy", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``dlm_policies`` from the emulator."""
    out: list[dict[str, Any]] = []
    for p in _policies(c):
        entry: dict[str, Any] = {"policy_id": p.get("PolicyId", "")}
        if p.get("Description"):
            entry["description"] = p["Description"]
        if p.get("State"):
            entry["state"] = p["State"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("dlm", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """DLM policies are not imported from real accounts."""
    return []


SERVICE = Service(
    name="dlm",
    label="DLM lifecycle policies",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("policy", names),
    completions={"policy": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="dlm_policies",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
