"""Amazon GuardDuty (v0.17).

Detectors. Score 96.4%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _detectors(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_detectors", "DetectorIds")


def names(c: Any) -> list[str]:
    """GuardDuty detectors by id."""
    return sorted(_detectors(c))


def details(port: int, name: str) -> Any:
    """The detector by id."""
    c = clients.client("guardduty", port)
    try:
        return c.get_detector(DetectorId=name)
    except Exception:
        raise RuntimeErrorWithHint(f"no GuardDuty detector '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:guardduty:REGION:ACCOUNT:detector/ID``."""
    if a.kind == "detector" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no GuardDuty detector in {full}")


SERVICE = Service(
    name="guardduty",
    label="GuardDuty detectors",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("detector", names),
    completions={"detector": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
