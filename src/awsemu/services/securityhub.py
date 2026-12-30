"""AWS Security Hub (v0.17).

Hub and standards. Score 82.8%.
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
    """Security Hub has no listable control-plane resources at top level."""
    return []


def details(port: int, name: str) -> Any:
    """Describe the hub."""
    c = clients.client("securityhub", port)
    try:
        return c.describe_hub()["HubArn"]
    except Exception:
        raise RuntimeErrorWithHint(f"no Security Hub '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:securityhub:REGION:ACCOUNT:hub/default``."""
    raise UsageError(f"no Security Hub resource in {full}")


SERVICE = Service(
    name="securityhub",
    label="Security Hub",
    names=names,
    details=details,
    describe=describe,
    missing={
        "watch": "not yet",
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
