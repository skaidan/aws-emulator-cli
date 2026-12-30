"""AWS Lightsail (v0.18).

Instances. Score 89.2%.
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


def _instances(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "get_instances", "instances")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Lightsail instances by name."""
    return sorted(i.get("name", "") for i in _instances(c))


def details(port: int, name: str) -> Any:
    """The instance by name."""
    c = clients.client("lightsail", port)
    for i in _instances(c):
        if i.get("name") == name:
            return i
    raise RuntimeErrorWithHint(f"no Lightsail instance '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:lightsail:REGION:ACCOUNT:Instance/NAME``."""
    if a.kind == "instance" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Lightsail instance in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Lightsail instances by name: created once, never changed or deleted."""
    c = clients.client("lightsail", port)
    for entry in seed.section("lightsail_instances"):
        name = entry["name"]
        try:
            existing = next((i for i in _instances(c) if i.get("name") == name), None)
            if existing:
                report.add("lightsail instance", name, "unchanged")
                continue
            args: dict[str, Any] = {"instanceName": name}
            if entry.get("blueprint_id"):
                args["blueprintId"] = entry["blueprint_id"]
            if entry.get("bundle_id"):
                args["bundleId"] = entry["bundle_id"]
            if entry.get("availability_zone"):
                args["availabilityZone"] = entry["availability_zone"]
            if entry.get("user_data"):
                args["userData"] = entry["user_data"]
            if entry.get("key_pair_name"):
                args["keyPairName"] = entry["key_pair_name"]
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_instances(instanceNames=[name], **args)
            report.add("lightsail instance", name, "created")
        except Exception as exc:
            report.add("lightsail instance", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``lightsail_instances`` from the emulator."""
    out: list[dict[str, Any]] = []
    for i in _instances(c):
        entry: dict[str, Any] = {"name": i.get("name", "")}
        if i.get("blueprintId"):
            entry["blueprint_id"] = i["blueprintId"]
        if i.get("bundleId"):
            entry["bundle_id"] = i["bundleId"]
        if i.get("availabilityZone"):
            entry["availability_zone"] = i["availabilityZone"]
        if i.get("state"):
            entry["state"] = i["state"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("lightsail", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Lightsail instances are not imported from real accounts."""
    return []


SERVICE = Service(
    name="lightsail",
    label="Lightsail instances",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("instance", names),
    completions={"instance": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="lightsail_instances",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
