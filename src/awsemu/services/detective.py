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
    """Detective graphs by ARN."""
    return sorted(g.get("Arn", "") for g in _graphs(c))


def details(port: int, name: str) -> Any:
    """The graph by ARN."""
    c = clients.client("detective", port)
    for g in _graphs(c):
        if g.get("Arn") == name:
            return g
    raise RuntimeErrorWithHint(f"no Detective graph '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:detective:REGION:ACCOUNT:graph/ID``."""
    if a.kind == "graph" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Detective graph in {full}")


SERVICE = Service(
    name="detective",
    label="Detective graphs",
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
