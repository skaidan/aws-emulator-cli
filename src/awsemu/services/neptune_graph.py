"""AWS Neptune Analytics (v0.17).

Graphs. Score 97.7%.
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


SERVICE = Service(
    name="neptune-graph",
    alias="neptune-analytics",
    label="Neptune Analytics graphs",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("graph", names),
    completions={"graph": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
