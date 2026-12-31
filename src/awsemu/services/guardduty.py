"""Amazon GuardDuty (v0.17).

Detectors. Score 96.4%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages
from ..seeding import Report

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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """GuardDuty detectors: created once, never changed or deleted."""
    c = clients.client("guardduty", port)
    for entry in seed.section("guardduty_detectors"):
        detector_id = entry.get("detector_id")
        if not detector_id:
            report.add("guardduty detector", "<missing id>", "failed", "detector_id required")
            continue
        try:
            existing = next((d for d in _detectors(c) if d == detector_id), None)
            if existing:
                report.add("guardduty detector", detector_id, "unchanged")
                continue
            args: dict[str, Any] = {"DetectorId": detector_id, "Enable": entry.get("enable", True)}
            if entry.get("finding_publishing_frequency"):
                args["FindingPublishingFrequency"] = entry["finding_publishing_frequency"]
            if entry.get("data_sources"):
                args["DataSources"] = entry["data_sources"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_detector(**args)
            report.add("guardduty detector", detector_id, "created")
        except Exception as exc:
            report.add("guardduty detector", detector_id, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("guardduty", port)
    for detector_id in _detectors(c):
        try:
            det = c.get_detector(DetectorId=detector_id)
            entry: dict[str, Any] = {"detector_id": detector_id}
            if det.get("FindingPublishingFrequency"):
                entry["finding_publishing_frequency"] = det["FindingPublishingFrequency"]
            out.append(entry)
        except Exception:
            pass
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """GuardDuty detectors are not imported from real accounts."""
    return []


SERVICE = Service(
    name="guardduty",
    label="GuardDuty detectors",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("detector", names),
    completions={"detector": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="guardduty_detectors",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
