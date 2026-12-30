"""AWS IAM Roles Anywhere (v0.18).

Trust profiles. Score 97.2%.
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


def _trust_profiles(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_profiles", "profiles")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """IAM Roles Anywhere trust profiles by name."""
    return sorted(p.get("name", "") for p in _trust_profiles(c))


def details(port: int, name: str) -> Any:
    """The trust profile by name."""
    c = clients.client("rolesanywhere", port)
    for p in _trust_profiles(c):
        if p.get("name") == name:
            return p
    raise RuntimeErrorWithHint(f"no IAM Roles Anywhere profile '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:rolesanywhere:REGION:ACCOUNT:profile/ID``."""
    if a.kind == "profile" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no IAM Roles Anywhere profile in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """IAM Roles Anywhere trust profiles by name: created once, never changed or deleted."""
    c = clients.client("rolesanywhere", port)
    for entry in seed.section("iam_roles_anywhere_profiles"):
        name = entry["name"]
        try:
            existing = next((p for p in _trust_profiles(c) if p.get("name") == name), None)
            if existing:
                report.add("iam roles anywhere profile", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("role_arn"):
                args["roleArn"] = entry["role_arn"]
            if entry.get("trust_anchor_arn"):
                args["trustAnchorArn"] = entry["trust_arn"]
            c.create_profile(**args)
            report.add("iam roles anywhere profile", name, "created")
        except Exception as exc:
            report.add("iam roles anywhere profile", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``iam_roles_anywhere_profiles`` from the emulator."""
    out: list[dict[str, Any]] = []
    for p in _trust_profiles(c):
        entry: dict[str, Any] = {"name": p.get("name", "")}
        if p.get("roleArn"):
            entry["role_arn"] = p["roleArn"]
        if p.get("trustAnchorArn"):
            entry["trust_arn"] = p["trustAnchorArn"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("rolesanywhere", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """IAM Roles Anywhere profiles are not imported from real accounts."""
    return []


SERVICE = Service(
    name="rolesanywhere",
    alias="iam-roles-anywhere",
    label="IAM Roles Anywhere trust profiles",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("profile", names),
    completions={"profile": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="iam_roles_anywhere_profiles",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
