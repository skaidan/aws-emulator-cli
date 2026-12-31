"""AWS Price List API (v0.18).

Pricing data for AWS services. Score 92.7%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot

if TYPE_CHECKING:
    from ..seeding import Report


def names(c: Any) -> list[str]:
    """Price List API has no listable control-plane resources at top level."""
    return []


def details(port: int, name: str) -> Any:
    """Get price list for a service."""
    c = clients.client("pricing", port)
    try:
        return c.get_products(ServiceCode=name, MaxResults=1)
    except Exception:
        raise RuntimeErrorWithHint(f"no Price List data for '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """Price List API does not use ARNs."""
    raise UsageError(f"no Price List ARN in {full}")


SERVICE = Service(
    name="pricing",
    alias="price-list-api",
    label="Price List API",
    names=names,
    details=details,
    describe=describe,
    seed_section="not yet",
    missing={
        "watch": "not yet",
        "completions": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
