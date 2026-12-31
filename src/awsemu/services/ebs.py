"""AWS EBS direct APIs (v0.17).

Snapshots and volumes. Score 100%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _snapshots(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_snapshots", "Snapshots")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """EBS snapshots by id."""
    return sorted(s.get("SnapshotId", "") for s in _snapshots(c))


def details(port: int, name: str) -> Any:
    """The snapshot by id."""
    c = clients.client("ebs", port)
    for s in _snapshots(c):
        if s.get("SnapshotId") == name:
            return s
    raise RuntimeErrorWithHint(f"no EBS snapshot '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:ebs:REGION:ACCOUNT:snapshot/ID``."""
    if a.kind == "snapshot" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no EBS snapshot in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """EBS snapshots by id: created once, never changed or deleted."""
    c = clients.client("ebs", port)
    for entry in seed.section("ebs_snapshots"):
        name = entry["snapshot_id"]
        try:
            existing = next((s for s in _snapshots(c) if s.get("SnapshotId") == name), None)
            if existing:
                report.add("ebs snapshot", name, "unchanged")
                continue
            args: dict[str, Any] = {"SnapshotId": name}
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_snapshot(**args)
            report.add("ebs snapshot", name, "created")
        except Exception as exc:
            report.add("ebs snapshot", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``ebs_snapshots`` from the emulator."""
    out: list[dict[str, Any]] = []
    for s in _snapshots(c):
        entry: dict[str, Any] = {"snapshot_id": s.get("SnapshotId", "")}
        if s.get("Description"):
            entry["description"] = s["Description"]
        if s.get("VolumeId"):
            entry["volume_id"] = s["VolumeId"]
        if s.get("State"):
            entry["state"] = s["State"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("ebs", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """EBS snapshots are not imported from real accounts."""
    return []


SERVICE = Service(
    name="ebs",
    alias="ebs-direct",
    arn="ec2",
    label="EBS snapshots",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("snapshot", names),
    completions={"snapshot": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="ebs_snapshots",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
