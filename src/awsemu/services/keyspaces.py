"""Amazon Keyspaces (for Apache Cassandra) (v0.17).

Keyspaces and tables. Score 83.3%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _keyspaces(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_keyspaces", "keyspaces")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Keyspaces by name."""
    return sorted(k.get("keyspaceName", "") for k in _keyspaces(c))


def details(port: int, name: str) -> Any:
    """The keyspace by name."""
    c = clients.client("keyspaces", port)
    for k in _keyspaces(c):
        if k.get("keyspaceName") == name:
            return k
    raise RuntimeErrorWithHint(f"no Keyspaces keyspace '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:cassandra:REGION:ACCOUNT:keyspace/NAME``."""
    if a.kind == "keyspace" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Keyspaces keyspace in {full}")


SERVICE = Service(
    name="keyspaces",
    label="Keyspaces keyspaces",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("keyspace", names),
    completions={"keyspace": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
