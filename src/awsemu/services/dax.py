"""Amazon DAX (v0.18).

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
    """``arn:aws:dax:REGION:ACCOUNT:cache/NAME``."""
    if a.kind == "cache" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no DAX cluster in {full}")


SERVICE = Service(
    name="dax",
    label="DAX clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cache", names),
    completions={"cache": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
