"""AWS Route 53 Resolver (v0.17).

Resolver endpoints and rules. Overview/describe and seeds.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _resolver_endpoints(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_resolver_endpoints", "ResolverEndpoints")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Route 53 Resolver endpoints by id."""
    return sorted(e.get("Id", "") for e in _resolver_endpoints(c))


def details(port: int, name: str) -> Any:
    """The resolver endpoint by id."""
    c = clients.client("route53resolver", port)
    for e in _resolver_endpoints(c):
        if e.get("Id") == name:
            return e
    raise RuntimeErrorWithHint(f"no Route 53 Resolver endpoint '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:route53resolver:REGION:ACCOUNT:resolver-endpoint/ID``."""
    if a.kind == "resolver-endpoint" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Route 53 Resolver resource in {full}")


SERVICE = Service(
    name="route53resolver",
    alias="route53-resolver",
    label="Route 53 Resolver endpoints",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("resolver-endpoint", names),
    completions={"resolver-endpoint": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
