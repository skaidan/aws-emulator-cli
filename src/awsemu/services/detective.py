"""Amazon Detective (v0.17).

Graphs. Score 93.3%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _graphs(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_graphs", "GraphList")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Detective graphs by id."""
    return sorted(g.get("GraphArn", "") for g in _graphs(c))


def details(port: int, name: str) -> Any:
    """The graph by ARN."""
    c = clients.client("detective", port)
    for g in _graphs(c):
        if g.get("GraphArn") == name:
            return g
    raise RuntimeErrorWithHint(f"no Detective graph '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:detective:REGION:ACCOUNT:graph/ID``."""
    if a.kind == "graph" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Detective graph in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Detective graphs by ARN: created once, never changed or deleted."""
    c = clients.client("detective", port)
    for entry in seed.section("detective_graphs"):
        name = entry["name"]
        try:
            existing = next((g for g in _graphs(c) if g.get("GraphArn") == name), None)
            if existing:
                report.add("detective graph", name, "unchanged")
                continue
            args: dict[str, Any] = {"GraphArn": name}
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_graph(**args)
            report.add("detective graph", name, "created")
        except Exception as exc:
            report.add("detective graph", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``detective_graphs`` from the emulator."""
    out: list[dict[str, Any]] = []
    for g in _graphs(c):
        entry: dict[str, Any] = {"name": g.get("GraphArn", "")}
        if g.get("Tags"):
            entry["tags"] = g["Tags"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("detective", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Detective graphs are not imported from real accounts."""
    return []


SERVICE = Service(
    name="detective",
    label="Detective graphs",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("graph", names),
    completions={"graph": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="detective_graphs",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
