"""Amazon Redshift (v0.17).

Clusters and the Redshift Data API. Score: Redshift 94.9%, Data API 100%.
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
    """Redshift clusters by identifier."""
    return sorted(cl.get("ClusterIdentifier", "") for cl in _clusters(c))


def details(port: int, name: str) -> Any:
    """The cluster by identifier."""
    c = clients.client("redshift", port)
    for cl in _clusters(c):
        if cl.get("ClusterIdentifier") == name:
            return cl
    raise RuntimeErrorWithHint(f"no Redshift cluster '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:redshift:REGION:ACCOUNT:cluster:NAME``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Redshift cluster in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Redshift clusters by identifier: created once, never changed or deleted."""
    c = clients.client("redshift", port)
    for entry in seed.section("redshift_clusters"):
        name = entry["name"]
        try:
            existing = next((cl for cl in _clusters(c) if cl.get("ClusterIdentifier") == name), None)
            if existing:
                report.add("redshift cluster", name, "unchanged")
                continue
            args: dict[str, Any] = {"ClusterIdentifier": name}
            if entry.get("node_type"):
                args["NodeType"] = entry["node_type"]
            if entry.get("number_of_nodes") is not None:
                args["NumberOfNodes"] = entry["number_of_nodes"]
            if entry.get("master_username"):
                args["MasterUsername"] = entry["master_username"]
            if entry.get("master_user_password"):
                args["MasterUserPassword"] = entry["master_user_password"]
            c.create_cluster(**args)
            report.add("redshift cluster", name, "created")
        except Exception as exc:
            report.add("redshift cluster", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``redshift_clusters`` from the emulator."""
    out: list[dict[str, Any]] = []
    for cl in _clusters(c):
        entry: dict[str, Any] = {"name": cl.get("ClusterIdentifier", "")}
        if cl.get("NodeType"):
            entry["node_type"] = cl["NodeType"]
        if cl.get("NumberOfNodes") is not None:
            entry["number_of_nodes"] = cl["NumberOfNodes"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("redshift", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Redshift clusters are not imported from real accounts."""
    return []


SERVICE = Service(
    name="redshift",
    label="Redshift clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="redshift_clusters",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
