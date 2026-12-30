"""AWS WAFv2 (v0.17).

Web ACLs, rule groups and IP sets. Overview/describe and seeds.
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


def _web_acls(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_web_acls", "WebACLs")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """WAFv2 web ACLs by name."""
    return sorted(w.get("Name", "") for w in _web_acls(c))


def details(port: int, name: str) -> Any:
    """The web ACL by name."""
    c = clients.client("wafv2", port)
    for w in _web_acls(c):
        if w.get("Name") == name:
            return w
    raise RuntimeErrorWithHint(f"no WAFv2 web ACL '{name}'", "List them with 'awsemu wafv2 ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:wafv2:REGION:ACCOUNT:regional/webacl/NAME/ID``."""
    if a.kind == "webacl" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no WAFv2 resource in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """WAFv2 web ACLs by name: created once, never changed or deleted."""
    c = clients.client("wafv2", port)
    for entry in seed.section("wafv2_web_acls"):
        name = entry["name"]
        try:
            existing = next((w for w in _web_acls(c) if w.get("Name") == name), None)
            if existing:
                report.add("wafv2 web acl", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name, "Scope": entry.get("scope", "REGIONAL")}
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("default_action"):
                args["DefaultAction"] = entry["default_action"]
            if entry.get("rules"):
                args["Rules"] = entry["rules"]
            if entry.get("visibility_config"):
                args["VisibilityConfig"] = entry["visibility_config"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_web_acl(**args)
            report.add("wafv2 web acl", name, "created")
        except Exception as exc:
            report.add("wafv2 web acl", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``wafv2_web_acls`` from the emulator."""
    out: list[dict[str, Any]] = []
    for w in _web_acls(c):
        entry: dict[str, Any] = {"name": w.get("Name", "")}
        if w.get("Id"):
            entry["id"] = w["Id"]
        if w.get("Scope"):
            entry["scope"] = w["Scope"]
        if w.get("DefaultAction"):
            entry["default_action"] = w["DefaultAction"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("wafv2", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """WAFv2 web ACLs are not imported from real accounts."""
    return []


SERVICE = Service(
    name="wafv2",
    label="WAFv2 web ACLs",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("webacl", names),
    completions={"webacl": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="wafv2_web_acls",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
