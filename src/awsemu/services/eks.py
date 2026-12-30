"""AWS EKS (v0.17).

Clusters and node groups. Overview/describe, seeds, snapshot and watch support.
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
    return pages(c, "list_clusters", "clusters")


def names(c: Any) -> list[str]:
    """EKS clusters by name."""
    return sorted(_clusters(c))


def details(port: int, name: str) -> Any:
    """The EKS cluster by name."""
    c = clients.client("eks", port)
    try:
        return c.describe_cluster(name=name)["cluster"]
    except Exception:
        raise RuntimeErrorWithHint(f"no EKS cluster '{name}'", "List them with 'awsemu eks ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:eks:REGION:ACCOUNT:cluster/NAME``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no EKS cluster in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """EKS clusters by name: created once, never changed or deleted."""
    c = clients.client("eks", port)
    for entry in seed.section("eks_clusters"):
        name = entry["name"]
        try:
            existing = next((cl for cl in _clusters(c) if cl == name), None)
            if existing:
                report.add("eks cluster", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("role_arn"):
                args["roleArn"] = entry["role_arn"]
            if entry.get("version"):
                args["version"] = entry["version"]
            c.create_cluster(**args)
            report.add("eks cluster", name, "created")
        except Exception as exc:
            report.add("eks cluster", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``eks_clusters`` from the emulator."""
    out: list[dict[str, Any]] = []
    for cl in _clusters(c):
        entry: dict[str, Any] = {"name": cl}
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("eks", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """EKS clusters are not imported from real accounts."""
    return []


SERVICE = Service(
    name="eks",
    label="EKS clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="eks_clusters",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
