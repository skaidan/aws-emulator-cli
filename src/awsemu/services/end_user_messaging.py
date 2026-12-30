"""AWS End User Messaging (v0.18).

Origination numbers and configuration sets. Score 85.5%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _origination_numbers(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_origination_numbers", "OriginationNumbers")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """End User Messaging origination numbers by phone number."""
    return sorted(n.get("PhoneNumber", "") for n in _origination_numbers(c))


def details(port: int, name: str) -> Any:
    """The origination number by phone number."""
    c = clients.client("sms-voice", port)
    for n in _origination_numbers(c):
        if n.get("PhoneNumber") == name:
            return n
    raise RuntimeErrorWithHint(f"no End User Messaging origination number '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:sms-voice:REGION:ACCOUNT:origination-number/NUMBER``."""
    if a.kind == "origination-number" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no End User Messaging origination number in {full}")


SERVICE = Service(
    name="sms-voice",
    alias="end-user-messaging",
    label="End User Messaging origination numbers",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("origination-number", names),
    completions={"origination-number": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
