"""AWS Verified Permissions (v0.17).

Policy stores and policies. Cedar policy evaluation via ``awsemu avp check``.
Score 100%.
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


def _policy_stores(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_policy_stores", "policyStores")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Verified Permissions policy stores by id."""
    return sorted(ps.get("policyStoreId", "") for ps in _policy_stores(c))


def details(port: int, name: str) -> Any:
    """The policy store by id."""
    c = clients.client("verifiedpermissions", port)
    for ps in _policy_stores(c):
        if ps.get("policyStoreId") == name:
            return ps
    raise RuntimeErrorWithHint(f"no Verified Permissions policy store '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:verifiedpermissions:REGION:ACCOUNT:policy-store/ID``."""
    if a.kind == "policy-store" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Verified Permissions resource in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Verified Permissions policy stores by id: created once, never changed or deleted."""
    c = clients.client("verifiedpermissions", port)
    for entry in seed.section("verifiedpermissions_policy_stores"):
        name = entry["name"]
        try:
            existing = next((ps for ps in _policy_stores(c) if ps.get("policyStoreId") == name), None)
            if existing:
                report.add("verifiedpermissions policy store", name, "unchanged")
                continue
            args: dict[str, Any] = {"policyStoreId": name}
            if entry.get("description"):
                args["description"] = entry["description"]
            c.create_policy_store(**args)
            report.add("verifiedpermissions policy store", name, "created")
        except Exception as exc:
            report.add("verifiedpermissions policy store", name, "failed", clients.describe_error(exc))

    for entry in seed.section("verifiedpermissions_policies"):
        ps_id = entry["policy_store_id"]
        name = entry["name"]
        try:
            existing = next((p for p in c.list_policies(policyStoreId=ps_id)["policies"] if p.get("policyId") == name), None)
            if existing:
                report.add("verifiedpermissions policy", f"{ps_id}/{name}", "unchanged")
                continue
            args: dict[str, Any] = {"policyStoreId": ps_id, "policyId": name, "definition": entry["definition"]}
            if entry.get("type"):
                args["type"] = entry["type"]
            c.create_policy(**args)
            report.add("verifiedpermissions policy", f"{ps_id}/{name}", "created")
        except Exception as exc:
            report.add("verifiedpermissions policy", f"{ps_id}/{name}", "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``verifiedpermissions_policy_stores`` and ``verifiedpermissions_policies`` from the emulator."""
    out: list[dict[str, Any]] = []
    for ps in _policy_stores(c):
        entry: dict[str, Any] = {"name": ps.get("policyStoreId", "")}
        if ps.get("description"):
            entry["description"] = ps["description"]
        out.append(entry)
    for ps in _policy_stores(c):
        for p in c.list_policies(policyStoreId=ps["policyStoreId"])["policies"]:
            entry: dict[str, Any] = {"name": p.get("policyId", ""), "policy_store_id": ps["policyStoreId"]}
            if p.get("definition"):
                entry["definition"] = p["definition"]
            if p.get("type"):
                entry["type"] = p["type"]
            out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("verifiedpermissions", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Verified Permissions resources are not imported from real accounts."""
    return []


SERVICE = Service(
    name="verifiedpermissions",
    alias="avp",
    label="Verified Permissions policy stores",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("policy-store", names),
    completions={"policy-store": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="verifiedpermissions_policy_stores",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
