"""AWS Neptune Analytics (v0.17).

Graphs. Score 97.7%.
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


def _graphs(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_graphs", "graphs")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Neptune Analytics graphs by id."""
    return sorted(g.get("graphId", "") for g in _graphs(c))


def details(port: int, name: str) -> Any:
    """The graph by id."""
    c = clients.client("neptune-graph", port)
    for g in _graphs(c):
        if g.get("graphId") == name:
            return g
    raise RuntimeErrorWithHint(f"no Neptune Analytics graph '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:neptune-graph:REGION:ACCOUNT:graph/ID``."""
    if a.kind == "graph" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Neptune Analytics graph in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Neptune Analytics graphs by id: created once, never changed or deleted."""
    c = clients.client("neptune-graph", port)
    for entry in seed.section("neptune_graphs"):
        name = entry["name"]
        try:
            existing = next((g for g in _graphs(c) if g.get("graphId") == name), None)
            if existing:
                report.add("neptune graph", name, "unchanged")
                continue
            args: dict[str, Any] = {"graphName": name}
            if entry.get("instance_type"):
                args["instanceType"] = entry["instance_type"]
            if entry.get("replication_factor") is not None:
                args["replicationFactor"] = entry["replication_factor"]
            c.create_graph(**args)
            report.add("neptune graph", name, "created")
        except Exception as exc:
            report.add("neptune graph", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``neptune_graphs`` from the emulator."""
    out: list[dict[str, Any]] = []
    for g in _graphs(c):
        entry: dict[str, Any] = {"name": g.get("graphId", "")}
        if g.get("instanceType"):
            entry["instance_type"] = g["instanceType"]
        if g.get("replicationFactor") is not None:
            entry["replication_factor"] = g["replicationFactor"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("neptune-graph", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Neptune Analytics graphs are not imported from real accounts."""
    return []


SERVICE = Service(
    name="neptune-graph",
    alias="neptune-analytics",
    label="Neptune Analytics graphs",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("graph", names),
    completions={"graph": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="neptune_graphs",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
