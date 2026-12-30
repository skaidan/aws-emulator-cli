"""Amazon DocumentDB Elastic (v0.17).

Clusters. Score 95.7%.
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


SERVICE = Service(
    name="docdb-elastic",
    alias="documentdb-elastic",
    label="DocumentDB Elastic clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
