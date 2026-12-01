"""Amazon CloudWatch Logs: log groups."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from .. import clients, errors
from ..arns import Arn
from ..jsontypes import OPTIONAL
from . import COMPLETE_MAX, Service, pages


@dataclass
class LogGroupOut:
    """One log group in ``awsemu cwlogs ls --json`` (AWS's field names)."""

    logGroupName: str
    storedBytes: int
    creationTime: int | None = field(default=None, metadata=OPTIONAL)
    retentionInDays: int | None = field(default=None, metadata=OPTIONAL)  # absent: never expires


@dataclass
class LogLine:
    """One event in ``awsemu cwlogs tail --json``, one per line."""

    timestamp: int  # milliseconds since the epoch
    logStreamName: str
    message: str
    eventId: str


def groups(c: Any) -> list[str]:
    return pages(c, "describe_log_groups", "logGroups", "logGroupName")


def events(c: Any, group: str, start_ms: int, pattern: str | None = None) -> list[dict[str, Any]]:
    """The events of a log group from ``start_ms`` on (``filter_log_events``, every page)."""
    kwargs: dict[str, Any] = {"logGroupName": group, "startTime": start_ms}
    if pattern:
        kwargs["filterPattern"] = pattern
    return pages(c, "filter_log_events", "events", **kwargs)


def follow(
    c: Any,
    group: str,
    start_ms: int,
    pattern: str | None = None,
    sleep: Callable[[float], None] = time.sleep,
    interval: float = 1.0,
) -> Iterator[dict[str, Any]]:
    """New events, forever. Each poll re-reads from the newest timestamp seen (inclusive, so an event
    that arrives late with that same timestamp isn't missed) and skips the ids already yielded at it:
    only those of the current newest timestamp are kept. Sleeps only when a poll found nothing new."""
    newest = start_ms
    seen: set[str] = set()
    while True:
        fresh = 0
        for ev in sorted(events(c, group, newest, pattern), key=lambda e: e["timestamp"]):
            if ev["timestamp"] < newest or (ev["timestamp"] == newest and ev["eventId"] in seen):
                continue
            if ev["timestamp"] > newest:
                newest, seen = ev["timestamp"], set()
            seen.add(ev["eventId"])
            fresh += 1
            yield ev
        if not fresh:
            sleep(interval)


def details(port: int, name: str) -> Any:
    found = clients.client("logs", port).describe_log_groups(logGroupNamePrefix=name).get("logGroups", [])
    return next((g for g in found if g["logGroupName"] == name), {"logGroupName": name})


def describe(a: Arn, port: int, full: str) -> Any:
    name = a.rest[:-2] if a.rest.endswith(":*") else a.rest
    found = clients.client("logs", port).describe_log_groups(logGroupNamePrefix=name).get("logGroups", [])
    match = [g for g in found if g["logGroupName"] == name]
    if not match:
        raise errors.AwsemuError(f"log group not found: {name}")
    return match[0]


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Ingestion, from the request bytes of PutLogEvents."""
    return [("logs.ingest_gb", float(call.get("bytes_in") or 0) / 1e9)] if call["operation"] == "PutLogEvents" else []


SERVICE = Service(
    name="logs",
    label="Log groups",
    names=groups,
    details=details,
    describe=describe,
    missing={
        "watch": "log groups are created by whatever logs, and rarely change: nothing to watch",
        "apply": "seeds have no log groups yet",
        "export": "seeds have no log groups yet",
        "seed_import": "seeds have no log groups yet",
    },
    completions={
        "log-group": lambda c, i: pages(c, "describe_log_groups", "logGroups", "logGroupName", cap=COMPLETE_MAX)
    },
    cost=cost,
)
