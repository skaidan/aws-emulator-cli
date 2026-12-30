"""Amazon CloudWatch Synthetics (v0.17).

Canaries. Score 87.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _canaries(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_canaries", "Canaries")


def names(c: Any) -> list[str]:
    """Synthetics canaries by name."""
    return sorted(canary.get("Name", "") for canary in _canaries(c))


def details(port: int, name: str) -> Any:
    """The canary by name."""
    c = clients.client("synthetics", port)
    for canary in _canaries(c):
        if canary.get("Name") == name:
            return canary
    raise RuntimeErrorWithHint(f"no Synthetics canary '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:synthetics:REGION:ACCOUNT:canary/NAME``."""
    if a.kind == "canary" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Synthetics canary in {full}")


SERVICE = Service(
    name="synthetics",
    label="CloudWatch Synthetics canaries",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("canary", names),
    completions={"canary": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
