"""Amazon RDS: DB instances and DB clusters (listing and describe only, until the emulator's scores improve)."""

from __future__ import annotations

from typing import Any

from .. import clients
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages

LISTING_ONLY = "listing only until the emulator's scores improve (ROADMAP v0.15)"
CLUSTER = "cluster:"  # a cluster's name in overview and the UI; an instance is just its identifier


def names(c: Any) -> list[str]:
    instances = pages(c, "describe_db_instances", "DBInstances", "DBInstanceIdentifier")
    return instances + [CLUSTER + n for n in pages(c, "describe_db_clusters", "DBClusters", "DBClusterIdentifier")]


def details(port: int, name: str) -> Any:
    """The instance, or the cluster (``cluster:NAME``), as RDS describes it."""
    c = clients.client("rds", port)
    cluster = name.startswith(CLUSTER)
    ident = name.removeprefix(CLUSTER)
    op, key, param = (
        ("describe_db_clusters", "DBClusters", "DBClusterIdentifier")
        if cluster
        else ("describe_db_instances", "DBInstances", "DBInstanceIdentifier")
    )
    try:
        ask: dict[str, Any] = {param: ident}
        found = pages(c, op, key, **ask)
    except client_error() as exc:
        if not is_error(exc, "NotFound"):
            raise
        found = []
    if not found:
        raise RuntimeErrorWithHint(
            f"no RDS {'cluster' if cluster else 'instance'} '{ident}'", "List them with 'awsemu overview -s rds'."
        )
    return clean(found[0])


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:rds:REGION:ACCOUNT:db:NAME`` or ``...:cluster:NAME``."""
    if a.kind == "db" and a.rest:
        return details(port, a.rest)
    if a.kind == "cluster" and a.rest:
        return details(port, CLUSTER + a.rest)
    raise UsageError(f"no instance or cluster in {full}", "Use arn:aws:rds:REGION:ACCOUNT:db:NAME or ...:cluster:NAME.")


SERVICE = Service(
    name="rds",
    label="RDS databases",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("db-instance", names),
    completions={"db-instance": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "apply": LISTING_ONLY,
        "export": LISTING_ONLY,
        "seed_import": LISTING_ONLY,
        "cost": LISTING_ONLY,
    },
)
