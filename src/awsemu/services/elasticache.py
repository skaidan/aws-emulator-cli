"""Amazon ElastiCache: cache clusters, replication groups and serverless caches (listing and describe only)."""

from __future__ import annotations

from typing import Any

from .. import clients
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages

LISTING_ONLY = "listing only until the emulator's scores improve (ROADMAP v0.15)"
# kind (as in the ARN) -> (operation, list key, name key and parameter). A cluster is just its id in overview and the
# UI; the others are "KIND:NAME".
KINDS = {
    "cluster": ("describe_cache_clusters", "CacheClusters", "CacheClusterId"),
    "replicationgroup": ("describe_replication_groups", "ReplicationGroups", "ReplicationGroupId"),
    "serverlesscache": ("describe_serverless_caches", "ServerlessCaches", "ServerlessCacheName"),
}


def names(c: Any) -> list[str]:
    out: list[str] = []
    for kind, (op, key, name) in KINDS.items():
        out += [n if kind == "cluster" else f"{kind}:{n}" for n in pages(c, op, key, name)]
    return out


def details(port: int, name: str) -> Any:
    """A cluster, ``replicationgroup:NAME`` or ``serverlesscache:NAME``, as ElastiCache describes it."""
    kind, _, ident = name.partition(":")
    if kind not in KINDS or not ident:
        kind, ident = "cluster", name
    op, key, param = KINDS[kind]
    try:
        ask: dict[str, Any] = {param: ident}
        found = pages(clients.client("elasticache", port), op, key, **ask)
    except client_error() as exc:
        if not is_error(exc, "NotFound"):
            raise
        found = []
    if not found:
        raise RuntimeErrorWithHint(
            f"no ElastiCache {kind} '{ident}'", "List them with 'awsemu overview -s elasticache'."
        )
    return clean(found[0])


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:elasticache:REGION:ACCOUNT:cluster:NAME``, ``replicationgroup:NAME`` or ``serverlesscache:NAME``."""
    if a.kind in KINDS and a.rest:
        return details(port, a.rest if a.kind == "cluster" else f"{a.kind}:{a.rest}")
    raise UsageError(
        f"no cache in {full}",
        "Use arn:aws:elasticache:REGION:ACCOUNT:cluster:NAME (or replicationgroup:NAME, serverlesscache:NAME).",
    )


SERVICE = Service(
    name="elasticache",
    label="ElastiCache clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cache-cluster", names),
    completions={"cache-cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "apply": LISTING_ONLY,
        "export": LISTING_ONLY,
        "seed_import": LISTING_ONLY,
        "cost": LISTING_ONLY,
    },
)
