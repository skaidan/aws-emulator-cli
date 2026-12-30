"""Amazon CloudFront (v0.17).

Distributions. KeyValueStore score is 0%. Overview/describe and seeds.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def _distributions(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_distributions", "DistributionList", "Items")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """CloudFront distributions by id/domain."""
    pairs: list[tuple[str, str]] = []
    for d in _distributions(c):
        pairs.append((d.get("Id", ""), d.get("DomainName", "")))
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The distribution by id."""
    c = clients.client("cloudfront", port)
    for d in _distributions(c):
        if d.get("Id") == name:
            return c.get_distribution(Id=name)["Distribution"]
    raise RuntimeErrorWithHint(f"no CloudFront distribution '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:cloudfront::ACCOUNT:distribution/ID``."""
    if a.kind == "distribution" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CloudFront distribution in {full}")


SERVICE = Service(
    name="cloudfront",
    label="CloudFront distributions",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("distribution", names),
    completions={"distribution": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
