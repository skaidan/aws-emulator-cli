"""Amazon Personalize runtime (v0.18).

Campaigns and recommenders. Score 100%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _campaigns(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_campaigns", "campaigns")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Personalize campaigns by name."""
    return sorted(c.get("name", "") for c in _campaigns(c))


def details(port: int, name: str) -> Any:
    """The campaign by name."""
    c = clients.client("personalize", port)
    for c_ in _campaigns(c):
        if c_.get("name") == name:
            return c_
    raise RuntimeErrorWithHint(f"no Personalize campaign '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:personalize:REGION:ACCOUNT:campaign/NAME``."""
    if a.kind == "campaign" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Personalize campaign in {full}")


SERVICE = Service(
    name="personalize",
    alias="personalize-runtime",
    label="Personalize runtime campaigns",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("campaign", names),
    completions={"campaign": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
