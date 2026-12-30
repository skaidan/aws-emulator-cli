"""Amazon EMR (v0.17).

Clusters. EMR Serverless job runs are recorded but not executed.
Score: EMR 90.2%, EMR Serverless 90.6%.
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
    return pages(c, "list_clusters", "Clusters")


def names(c: Any) -> list[str]:
    """EMR clusters by id."""
    return sorted(cl.get("Id", "") for cl in _clusters(c))


def details(port: int, name: str) -> Any:
    """The cluster by id."""
    c = clients.client("emr", port)
    for cl in _clusters(c):
        if cl.get("Id") == name:
            return cl
    raise RuntimeErrorWithHint(f"no EMR cluster '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:elasticmapreduce:REGION:ACCOUNT:cluster/ID``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no EMR cluster in {full}")


SERVICE = Service(
    name="emr",
    label="EMR clusters",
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
