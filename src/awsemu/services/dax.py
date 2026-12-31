"""Amazon DAX (v0.17).

Clusters. Score 92.6%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _clusters(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_clusters", "Clusters")


def names(c: Any) -> list[str]:
    """DAX clusters by name."""
    return sorted(cl.get("ClusterName", "") for cl in _clusters(c))


def details(port: int, name: str) -> Any:
    """The cluster by name."""
    c = clients.client("dax", port)
    for cl in _clusters(c):
        if cl.get("ClusterName") == name:
            return cl
    raise RuntimeErrorWithHint(f"no DAX cluster '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:dax:REGION:ACCOUNT:cluster/NAME``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no DAX cluster in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """DAX clusters by name: created once, never changed or deleted."""
    c = clients.client("dax", port)
    for entry in seed.section("dax_clusters"):
        name = entry["name"]
        try:
            existing = next((cl for cl in _clusters(c) if cl.get("ClusterName") == name), None)
            if existing:
                report.add("dax cluster", name, "unchanged")
                continue
            args: dict[str, Any] = {"ClusterName": name}
            if entry.get("node_type"):
                args["NodeType"] = entry["node_type"]
            if entry.get("replication_factor") is not None:
                args["ReplicationFactor"] = entry["replication_factor"]
            if entry.get("availability_zones"):
                args["AvailabilityZones"] = entry["availability_zones"]
            if entry.get("subnet_group_name"):
                args["SubnetGroupName"] = entry["subnet_group_name"]
            if entry.get("security_group_ids"):
                args["SecurityGroupIds"] = entry["security_group_ids"]
            if entry.get("iam_role_arn"):
                args["IamRoleArn"] = entry["iam_role_arn"]
            if entry.get("parameter_group_name"):
                args["ParameterGroupName"] = entry["parameter_group_name"]
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_cluster(**args)
            report.add("dax cluster", name, "created")
        except Exception as exc:
            report.add("dax cluster", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``dax_clusters`` from the emulator."""
    out: list[dict[str, Any]] = []
    for cl in _clusters(c):
        entry: dict[str, Any] = {"name": cl.get("ClusterName", "")}
        if cl.get("ClusterArn"):
            entry["arn"] = cl["ClusterArn"]
        if cl.get("NodeType"):
            entry["node_type"] = cl["NodeType"]
        if cl.get("ClusterDiscoveryEndpoint"):
            entry["cluster_discovery_endpoint"] = cl["ClusterDiscoveryEndpoint"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("dax", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """DAX clusters are not imported from real accounts."""
    return []


SERVICE = Service(
    name="dax",
    label="DAX clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="dax_clusters",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
