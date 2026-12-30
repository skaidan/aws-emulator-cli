"""Amazon Kinesis Video (v0.17).

Streams. Score 100%.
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


def _streams(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_streams", "StreamInfoList")


def names(c: Any) -> list[str]:
    """Kinesis Video streams by name."""
    return sorted(s.get("StreamName", "") for s in _streams(c))


def details(port: int, name: str) -> Any:
    """The stream by name."""
    c = clients.client("kinesisvideo", port)
    for s in _streams(c):
        if s.get("StreamName") == name:
            return s
    raise RuntimeErrorWithHint(f"no Kinesis Video stream '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:kinesisvideo:REGION:ACCOUNT:stream/NAME/ID``."""
    if a.kind == "stream" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Kinesis Video stream in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Kinesis Video streams by name: created once, never changed or deleted."""
    c = clients.client("kinesisvideo", port)
    for entry in seed.section("kinesis_video_streams"):
        name = entry["name"]
        try:
            existing = next((s for s in _streams(c) if s.get("StreamName") == name), None)
            if existing:
                report.add("kinesis video stream", name, "unchanged")
                continue
            args: dict[str, Any] = {"StreamName": name}
            if entry.get("stream_type"):
                args["StreamType"] = entry["stream_type"]
            if entry.get("data_retention_in_hours") is not None:
                args["DataRetentionInHours"] = entry["data_retention_in_hours"]
            if entry.get("kms_key_id"):
                args["KmsKeyId"] = entry["kms_key_id"]
            if entry.get("device_name"):
                args["DeviceName"] = entry["device_name"]
            c.create_stream(**args)
            report.add("kinesis video stream", name, "created")
        except Exception as exc:
            report.add("kinesis video stream", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``kinesis_video_streams`` from the emulator."""
    out: list[dict[str, Any]] = []
    for s in _streams(c):
        entry: dict[str, Any] = {"name": s.get("StreamName", "")}
        if s.get("StreamType"):
            entry["stream_type"] = s["StreamType"]
        if s.get("DataRetentionInHours") is not None:
            entry["data_retention_in_hours"] = s["DataRetentionInHours"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("kinesisvideo", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Kinesis Video streams are not imported from real accounts."""
    return []


SERVICE = Service(
    name="kinesisvideo",
    label="Kinesis Video streams",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("stream", names),
    completions={"stream": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="kinesis_video_streams",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
