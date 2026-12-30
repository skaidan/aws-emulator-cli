"""Amazon MemoryDB (v0.17).

Clusters. Score 73.0%.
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


def _clusters(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_clusters", "Clusters")


def names(c: Any) -> list[str]:
    """MemoryDB clusters by name."""
    return sorted(cl.get("Name", "") for cl in _clusters(c))


def details(port: int, name: str) -> Any:
    """The cluster by name."""
    c = clients.client("memorydb", port)
    for cl in _clusters(c):
        if cl.get("Name") == name:
            return cl
    raise RuntimeErrorWithHint(f"no MemoryDB cluster '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:memorydb:REGION:ACCOUNT:cluster/NAME``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no MemoryDB cluster in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """MemoryDB clusters by name: created once, never changed or deleted."""
    c = clients.client("memorydb", port)
    for entry in seed.section("memorydb_clusters"):
        name = entry["name"]
        try:
            existing = next((cl for cl in _clusters(c) if cl.get("Name") == name), None)
            if existing:
                report.add("memorydb cluster", name, "unchanged")
                continue
            args: dict[str, Any] = {"ClusterName": name}
            if entry.get("node_type"):
                args["NodeType"] = entry["node_type"]
            if entry.get("num_nodes") is not None:
                args["NumNodes"] = entry["num_nodes"]
            if entry.get("acl_name"):
                args["ACLName"] = entry["acl_name"]
            if entry.get("subnet_group_name"):
                args["SubnetGroupName"] = entry["subnet_group_name"]
            c.create_cluster(**args)
            report.add("memorydb cluster", name, "created")
        except Exception as exc:
            report.add("memorydb cluster", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``memorydb_clusters`` from the emulator."""
    out: list[dict[str, Any]] = []
    for cl in _clusters(c):
        entry: dict[str, Any] = {"name": cl.get("Name", "")}
        if cl.get("NodeType"):
            entry["node_type"] = cl["NodeType"]
        if cl.get("NumNodes") is not None:
            entry["num_nodes"] = cl["NumNodes"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("memorydb", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """MemoryDB clusters are not imported from real accounts."""
    return []


SERVICE = Service(
    name="memorydb",
    label="MemoryDB clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="memorydb_clusters",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
