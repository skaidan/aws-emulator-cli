"""AWS EKS (v0.17).

Clusters and node groups. Overview/describe and seeds.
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


SERVICE = Service(
    name="eks",
    label="EKS clusters",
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
