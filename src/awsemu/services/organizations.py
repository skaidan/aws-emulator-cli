"""AWS Organizations (v0.18).

Accounts, organizational units and policies. Score not separately rated.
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


def _accounts(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_accounts", "Accounts")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Organizations accounts by name."""
    return sorted(a.get("Name", "") for a in _accounts(c))


def details(port: int, name: str) -> Any:
    """The account by name."""
    c = clients.client("organizations", port)
    for a in _accounts(c):
        if a.get("Name") == name:
            return a
    raise RuntimeErrorWithHint(f"no Organizations account '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:organizations::ACCOUNT:account/o-xxx/ACCOUNT_ID``."""
    if a.kind == "account" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Organizations account in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Organizations accounts by name: created once, never changed or deleted."""
    c = clients.client("organizations", port)
    for entry in seed.section("organizations_accounts"):
        name = entry["name"]
        try:
            existing = next((a for a in _accounts(c) if a.get("Name") == name), None)
            if existing:
                report.add("organizations account", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("email"):
                args["Email"] = entry["email"]
            if entry.get("role_name"):
                args["RoleName"] = entry["role_name"]
            c.create_account(**args)
            report.add("organizations account", name, "created")
        except Exception as exc:
            report.add("organizations account", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``organizations_accounts`` from the emulator."""
    out: list[dict[str, Any]] = []
    for a in _accounts(c):
        entry: dict[str, Any] = {"name": a.get("Name", "")}
        if a.get("Id"):
            entry["id"] = a["Id"]
        if a.get("Arn"):
            entry["arn"] = a["Arn"]
        if a.get("Email"):
            entry["email"] = a["Email"]
        if a.get("Status"):
            entry["status"] = a["Status"]
        if a.get("JoinedMethod"):
            entry["joined_method"] = a["JoinedMethod"]
        if a.get("JoinedTimestamp"):
            entry["joined_timestamp"] = str(a["JoinedTimestamp"])
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("organizations", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Organizations accounts are not imported from real accounts."""
    return []


SERVICE = Service(
    name="organizations",
    label="Organizations accounts",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("account", names),
    completions={"account": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="organizations_accounts",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
