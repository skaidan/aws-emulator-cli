"""Amazon DocumentDB Elastic (v0.17).

Clusters. Score 95.7%.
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


def _clusters(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_clusters", "clusters")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """DocumentDB Elastic clusters by name."""
    return sorted(cl.get("clusterName", "") for cl in _clusters(c))


def details(port: int, name: str) -> Any:
    """The cluster by name."""
    c = clients.client("docdb-elastic", port)
    for cl in _clusters(c):
        if cl.get("clusterName") == name:
            return cl
    raise RuntimeErrorWithHint(f"no DocumentDB Elastic cluster '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:docdb-elastic:REGION:ACCOUNT:cluster/NAME``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no DocumentDB Elastic cluster in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """DocumentDB Elastic clusters: created once, never changed or deleted."""
    c = clients.client("docdb-elastic", port)
    for entry in seed.section("documentdb_elastic_clusters"):
        name = entry["name"]
        try:
            existing = next((cl for cl in _clusters(c) if cl.get("clusterName") == name), None)
            if existing:
                report.add("documentdb-elastic cluster", name, "unchanged")
                continue
            args: dict[str, Any] = {"clusterName": name, "authType": entry.get("auth_type", "PLAIN_TEXT")}
            if entry.get("admin_user_name"):
                args["adminUserName"] = entry["admin_user_name"]
            if entry.get("admin_user_password"):
                args["adminUserPassword"] = entry["admin_user_password"]
            if entry.get("shard_count"):
                args["shardCount"] = entry["shard_count"]
            if entry.get("shard_instance_count"):
                args["shardInstanceCount"] = entry["shard_instance_count"]
            if entry.get("subnet_ids"):
                args["subnetIds"] = entry["subnet_ids"]
            if entry.get("vpc_security_group_ids"):
                args["vpcSecurityGroupIds"] = entry["vpc_security_group_ids"]
            if entry.get("tags"):
                args["tags"] = [{"key": k, "value": v} for k, v in entry["tags"].items()]
            c.create_cluster(**args)
            report.add("documentdb-elastic cluster", name, "created")
        except Exception as exc:
            report.add("documentdb-elastic cluster", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("docdb-elastic", port)
    for cl in _clusters(c):
        entry: dict[str, Any] = {"name": cl.get("clusterName", "")}
        if cl.get("authType"):
            entry["auth_type"] = cl["authType"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """DocumentDB Elastic clusters are not imported from real accounts."""
    return []


SERVICE = Service(
    name="docdb-elastic",
    alias="documentdb-elastic",
    label="DocumentDB Elastic clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="documentdb_elastic_clusters",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
