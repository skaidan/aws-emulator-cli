"""Amazon Redshift (v0.17).

Clusters and the Redshift Data API. Score: Redshift 94.9%, Data API 100%.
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
    """Redshift clusters by identifier."""
    return sorted(cl.get("ClusterIdentifier", "") for cl in _clusters(c))


def details(port: int, name: str) -> Any:
    """The cluster by identifier."""
    c = clients.client("redshift", port)
    for cl in _clusters(c):
        if cl.get("ClusterIdentifier") == name:
            return cl
    raise RuntimeErrorWithHint(f"no Redshift cluster '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:redshift:REGION:ACCOUNT:cluster:NAME``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Redshift cluster in {full}")


SERVICE = Service(
    name="redshift",
    label="Redshift clusters",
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
