"""AWS Cloud Map (v0.17).

Namespaces, services and instances. Overview/describe and seeds.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def _namespaces(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_namespaces", "Namespaces")
    except Exception:
        return []


def _services(c: Any, namespace_id: str) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_services", "Services", Filters=[{"Name": "NAMESPACE_ID", "Values": [namespace_id], "Condition": "EQ"}])
    except Exception:
        return []


def _instances(c: Any, namespace_id: str, service_id: str) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_instances", "Instances", Filters=[{"Name": "NAMESPACE_ID", "Values": [namespace_id], "Condition": "EQ"}, {"Name": "SERVICE_ID", "Values": [service_id], "Condition": "EQ"}])
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Cloud Map namespaces by name/id."""
    pairs: list[tuple[str, str]] = []
    for ns in _namespaces(c):
        pairs.append((ns.get("Name", ""), ns.get("Id", "")))
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The namespace by name or id."""
    c = clients.client("servicediscovery", port)
    for ns in _namespaces(c):
        if ns.get("Name") == name or ns.get("Id") == name:
            return ns
    raise RuntimeErrorWithHint(f"no Cloud Map namespace '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:servicediscovery:REGION:ACCOUNT:namespace/ID``."""
    if a.kind == "namespace" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Cloud Map namespace in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Cloud Map namespaces, services and instances by id: created once, never changed or deleted."""
    c = clients.client("servicediscovery", port)
    for entry in seed.section("servicediscovery_namespaces"):
        name = entry["name"]
        try:
            existing = next((ns for ns in _namespaces(c) if ns.get("Name") == name or ns.get("Id") == name), None)
            if existing:
                report.add("servicediscovery namespace", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("type"):
                args["Type"] = entry["type"]
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("properties"):
                args["Properties"] = entry["properties"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_namespace(**args)
            report.add("servicediscovery namespace", name, "created")
        except Exception as exc:
            report.add("servicediscovery namespace", name, "failed", clients.describe_error(exc))

    for entry in seed.section("servicediscovery_services"):
        namespace_id = entry["namespace_id"]
        name = entry["name"]
        try:
            existing = next((s for s in _services(c, namespace_id) if s.get("Name") == name), None)
            if existing:
                report.add("servicediscovery service", f"{namespace_id}/{name}", "unchanged")
                continue
            args: dict[str, Any] = {"Name": name, "NamespaceId": namespace_id}
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("dns_config"):
                args["DnsConfig"] = entry["dns_config"]
            if entry.get("health_check_custom_config"):
                args["HealthCheckCustomConfig"] = entry["health_check_custom_config"]
            if entry.get("health_check_config"):
                args["HealthCheckConfig"] = entry["health_check_config"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_service(**args)
            report.add("servicediscovery service", f"{namespace_id}/{name}", "created")
        except Exception as exc:
            report.add("servicediscovery service", f"{namespace_id}/{name}", "failed", clients.describe_error(exc))

    for entry in seed.section("servicediscovery_instances"):
        namespace_id = entry["namespace_id"]
        service_id = entry["service_id"]
        instance_id = entry["instance_id"]
        try:
            existing = next((i for i in _instances(c, namespace_id, service_id) if i.get("Id") == instance_id), None)
            if existing:
                report.add("servicediscovery instance", f"{namespace_id}/{service_id}/{instance_id}", "unchanged")
                continue
            args: dict[str, Any] = {"InstanceId": instance_id, "ServiceId": service_id}
            if entry.get("attributes"):
                args["Attributes"] = entry["attributes"]
            c.register_instance(**args)
            report.add("servicediscovery instance", f"{namespace_id}/{service_id}/{instance_id}", "created")
        except Exception as exc:
            report.add("servicediscovery instance", f"{namespace_id}/{service_id}/{instance_id}", "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``servicediscovery_namespaces``, ``servicediscovery_services``, ``servicediscovery_instances`` from the emulator."""
    out: list[dict[str, Any]] = []
    for ns in _namespaces(c):
        entry: dict[str, Any] = {"name": ns.get("Name", ""), "id": ns.get("Id", "")}
        if ns.get("Type"):
            entry["type"] = ns["Type"]
        if ns.get("Description"):
            entry["description"] = ns["Description"]
        if ns.get("Properties"):
            entry["properties"] = ns["Properties"]
        out.append(entry)
    for ns in _namespaces(c):
        namespace_id = ns.get("Id", "")
        for s in _services(c, namespace_id):
            entry: dict[str, Any] = {"namespace_id": namespace_id, "name": s.get("Name", "")}
            if s.get("Id"):
                entry["id"] = s["Id"]
            if s.get("Description"):
                entry["description"] = s["Description"]
            out.append(entry)
        for s in _services(c, namespace_id):
            service_id = s.get("Id", "")
            for i in _instances(c, namespace_id, service_id):
                entry: dict[str, Any] = {"namespace_id": namespace_id, "service_id": service_id, "instance_id": i.get("Id", "")}
                if i.get("Attributes"):
                    entry["attributes"] = i["Attributes"]
                out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("servicediscovery", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Cloud Map resources are not imported from real accounts."""
    return []


SERVICE = Service(
    name="servicediscovery",
    alias="cloud-map",
    label="Cloud Map namespaces, services and instances",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("namespace", names),
    completions={"namespace": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="servicediscovery_namespaces",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
