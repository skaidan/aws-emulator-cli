"""AWS EventBridge V2 (v0.18).

Event buses via the new API. Score 87.5%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _event_buses(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_event_buses", "EventBuses")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """EventBridge V2 event buses by name."""
    return sorted(b.get("Name", "") for b in _event_buses(c))


def details(port: int, name: str) -> Any:
    """The event bus by name."""
    c = clients.client("events", port)
    for b in _event_buses(c):
        if b.get("Name") == name:
            return b
    raise RuntimeErrorWithHint(f"no EventBridge V2 event bus '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:events:REGION:ACCOUNT:event-bus/NAME``."""
    if a.kind == "event-bus" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no EventBridge V2 event bus in {full}")


SERVICE = Service(
    name="events",
    alias="eventbridge-v2",
    label="EventBridge V2 event buses",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("event-bus", names),
    completions={"event-bus": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
