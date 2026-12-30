"""AWS Aurora DSQL (v0.18).

Clusters. Score 78.7%.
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
    try:
        return pages(c, "list_clusters", "clusters")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Aurora DSQL clusters by name."""
    return sorted(cl.get("clusterName", "") for cl in _clusters(c))


def details(port: int, name: str) -> Any:
    """The cluster by name."""
    c = clients.client("dsql", port)
    for cl in _clusters(c):
        if cl.get("clusterName") == name:
            return cl
    raise RuntimeErrorWithHint(f"no Aurora DSQL cluster '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:dsql:REGION:ACCOUNT:cluster/NAME``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Aurora DSQL cluster in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Aurora DSQL clusters by name: created once, never changed or deleted."""
    c = clients.client("dsql", port)
    for entry in seed.section("aurora_dsql_clusters"):
        name = entry["name"]
        try:
            existing = next((cl for cl in _clusters(c) if cl.get("clusterName") == name), None)
            if existing:
                report.add("aurora dsql cluster", name, "unchanged")
                continue
            args: dict[str, Any] = {"clusterName": name}
            if entry.get("replica_count") is not None:
                args["replicaCount"] = entry["replica_count"]
            c.create_cluster(**args)
            report.add("aurora dsql cluster", name, "created")
        except Exception as exc:
            report.add("aurora dsql cluster", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``aurora_dsql_clusters`` from the emulator."""
    out: list[dict[str, Any]] = []
    for cl in _clusters(c):
        entry: dict[str, Any] = {"name": cl.get("clusterName", "")}
        if cl.get("replicaCount") is not None:
            entry["replica_count"] = cl["replicaCount"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("dsql", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Aurora DSQL clusters are not imported from real accounts."""
    return []


SERVICE = Service(
    name="dsql",
    alias="aurora-dsql",
    label="Aurora DSQL clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="aurora_dsql_clusters",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
