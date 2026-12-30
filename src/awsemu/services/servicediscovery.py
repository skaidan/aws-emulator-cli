"""AWS Cloud Map (v0.17).

Namespaces, services and instances. Overview/describe and seeds.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def _namespaces(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_namespaces", "Namespaces")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Cloud Map namespaces by name/id."""
    pairs: list[tuple[str, str]] = []
    for ns in _namespaces(c):
        pairs.append((ns.get("Name", ""), ns.get("Id", "")))
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The namespace by name or id."""
    c = clients.client("servicediscovery", port)
    for ns in _namespaces(c):
        if ns.get("Name") == name or ns.get("Id") == name:
            return ns
    raise RuntimeErrorWithHint(f"no Cloud Map namespace '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:servicediscovery:REGION:ACCOUNT:namespace/ID``."""
    if a.kind == "namespace" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Cloud Map namespace in {full}")


SERVICE = Service(
    name="servicediscovery",
    alias="cloud-map",
    label="Cloud Map namespaces",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("namespace", names),
    completions={"namespace": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
