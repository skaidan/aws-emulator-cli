"""AWS IAM Identity Center (v0.17).

Permission sets and instances. Score: SSO admin 92.1%, Identity Store 100%.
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


def _instances(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_instances", "Instances")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """IAM Identity Center instances by ARN."""
    return sorted(i.get("InstanceArn", "") for i in _instances(c))


def details(port: int, name: str) -> Any:
    """The instance by ARN."""
    c = clients.client("sso-admin", port)
    for i in _instances(c):
        if i.get("InstanceArn") == name:
            return i
    raise RuntimeErrorWithHint(f"no IAM Identity Center instance '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:sso:::instance/ID``."""
    if a.kind == "instance" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no IAM Identity Center instance in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """IAM Identity Center instances: created once, never changed or deleted."""
    c = clients.client("sso-admin", port)
    for entry in seed.section("sso_admin_instances"):
        name = entry["name"]
        try:
            existing = next((i for i in _instances(c) if i.get("Name") == name), None)
            if existing:
                report.add("sso-admin instance", name, "unchanged")
                continue
            c.create_instance(Name=name)
            report.add("sso-admin instance", name, "created")
        except Exception as exc:
            report.add("sso-admin instance", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("sso-admin", port)
    for i in _instances(c):
        entry: dict[str, Any] = {"name": i.get("Name", "")}
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """IAM Identity Center instances are not imported from real accounts."""
    return []


SERVICE = Service(
    name="sso-admin",
    alias="identity-center",
    arn="sso",
    label="IAM Identity Center instances",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("instance", names),
    completions={"instance": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="sso_admin_instances",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
