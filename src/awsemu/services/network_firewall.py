"""AWS Network Firewall (v0.18).

Firewalls and firewall policies. Score 88.1%.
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


def _firewalls(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_firewalls", "Firewalls")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Network Firewall firewalls by name."""
    return sorted(f.get("FirewallName", "") for f in _firewalls(c))


def details(port: int, name: str) -> Any:
    """The firewall by name."""
    c = clients.client("network-firewall", port)
    for f in _firewalls(c):
        if f.get("FirewallName") == name:
            return f
    raise RuntimeErrorWithHint(f"no Network Firewall firewall '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:network-firewall:REGION:ACCOUNT:firewall/NAME``."""
    if a.kind == "firewall" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Network Firewall firewall in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Network Firewall firewalls: created once, never changed or deleted."""
    c = clients.client("network-firewall", port)
    for entry in seed.section("network_firewall_firewalls"):
        name = entry["name"]
        try:
            existing = next((f for f in _firewalls(c) if f.get("FirewallName") == name), None)
            if existing:
                report.add("network-firewall firewall", name, "unchanged")
                continue
            args: dict[str, Any] = {"FirewallName": name, "FirewallPolicyArn": entry["firewall_policy_arn"]}
            if entry.get("vpc_id"):
                args["VpcId"] = entry["vpc_id"]
            if entry.get("subnet_mappings"):
                args["SubnetMappings"] = entry["subnet_mappings"]
            if entry.get("delete_protection") is not None:
                args["DeleteProtection"] = entry["delete_protection"]
            if entry.get("subnet_change_protection") is not None:
                args["SubnetChangeProtection"] = entry["subnet_change_protection"]
            if entry.get("firewall_policy_change_protection") is not None:
                args["FirewallPolicyChangeProtection"] = entry["firewall_policy_change_protection"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_firewall(**args)
            report.add("network-firewall firewall", name, "created")
        except Exception as exc:
            report.add("network-firewall firewall", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("network-firewall", port)
    for f in _firewalls(c):
        entry: dict[str, Any] = {"name": f.get("FirewallName", "")}
        if f.get("FirewallPolicyArn"):
            entry["firewall_policy_arn"] = f["FirewallPolicyArn"]
        if f.get("VpcId"):
            entry["vpc_id"] = f["VpcId"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Network Firewall firewalls are not imported from real accounts."""
    return []


SERVICE = Service(
    name="network-firewall",
    alias="network-firewall",
    label="Network Firewall firewalls",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("firewall", names),
    completions={"firewall": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="network_firewall_firewalls",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
