"""AWS Kinesis Analytics V2 (v0.17).

Applications. Score 96.9%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _applications(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_applications", "ApplicationSummaries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Kinesis Analytics V2 applications by name."""
    return sorted(a.get("ApplicationName", "") for a in _applications(c))


def details(port: int, name: str) -> Any:
    """The application by name."""
    c = clients.client("kinesisanalyticsv2", port)
    for a in _applications(c):
        if a.get("ApplicationName") == name:
            return a
    raise RuntimeErrorWithHint(f"no Kinesis Analytics application '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:kinesisanalytics:REGION:ACCOUNT:application/NAME``."""
    if a.kind == "application" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Kinesis Analytics application in {full}")


SERVICE = Service(
    name="kinesisanalyticsv2",
    alias="kinesis-analytics-v2",
    label="Kinesis Analytics V2 applications",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("application", names),
    completions={"application": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
