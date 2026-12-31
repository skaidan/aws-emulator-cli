"""AWS EventBridge V2 (v0.18).

Event buses. Score 87.5%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """EventBridge V2 event buses by name: created once, never changed or deleted."""
    c = clients.client("events", port)
    for entry in seed.section("eventbridge_v2_event_buses"):
        name = entry["name"]
        try:
            existing = next((b for b in _event_buses(c) if b.get("Name") == name), None)
            if existing:
                report.add("eventbridge v2 event bus", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("event_source_name"):
                args["EventSourceName"] = entry["event_source_name"]
            if entry.get("policy"):
                args["Policy"] = entry["policy"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_event_bus(**args)
            report.add("eventbridge v2 event bus", name, "created")
        except Exception as exc:
            report.add("eventbridge v2 event bus", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``eventbridge_v2_event_buses`` from the emulator."""
    out: list[dict[str, Any]] = []
    for b in _event_buses(c):
        entry: dict[str, Any] = {"name": b.get("Name", "")}
        if b.get("EventBusArn"):
            entry["event_bus_arn"] = b["EventBusArn"]
        if b.get("Policy"):
            entry["policy"] = b["Policy"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("events", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """EventBridge V2 event buses are not imported from real accounts."""
    return []


SERVICE = Service(
    name="eventbridge-v2",
    alias="eventbridge-v2",
    arn="events",
    label="EventBridge V2 event buses",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("event-bus", names),
    completions={"event-bus": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="eventbridge_v2_event_buses",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
