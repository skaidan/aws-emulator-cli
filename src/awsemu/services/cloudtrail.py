"""AWS CloudTrail (v0.17).

Show the management events the emulator records, next to the proxy's calls.
Trails can be seeded, exported and imported.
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


def _trails(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_trails", "trailList")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """CloudTrail trails by name."""
    return sorted(t.get("Name", "") for t in _trails(c))


def details(port: int, name: str) -> Any:
    """The trail by name."""
    c = clients.client("cloudtrail", port)
    for t in _trails(c):
        if t.get("Name") == name:
            try:
                return c.describe_trails(trailNameList=[name])["trailList"][0]
            except Exception:
                return t
    raise RuntimeErrorWithHint(f"no CloudTrail trail '{name}'", "List them with 'awsemu cloudtrail ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:cloudtrail:REGION:ACCOUNT:trail/NAME``."""
    if a.kind == "trail" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CloudTrail trail in {full}", "Use arn:aws:cloudtrail:REGION:ACCOUNT:trail/NAME.")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """CloudTrail trails by name: created once, never changed or deleted."""
    c = clients.client("cloudtrail", port)
    for entry in seed.section("trails"):
        name = entry["name"]
        try:
            existing = next((t for t in _trails(c) if t.get("Name") == name), None)
            if existing:
                report.add("trail", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("s3_bucket"):
                args["S3BucketName"] = entry["s3_bucket"]
            if entry.get("s3_prefix"):
                args["S3KeyPrefix"] = entry["s3_prefix"]
            if entry.get("sns_topic"):
                args["SnsTopicName"] = entry["sns_topic"]
            if entry.get("include_global_service_events") is not None:
                args["IncludeGlobalServiceEvents"] = entry["include_global_service_events"]
            if entry.get("is_multi_region_trail") is not None:
                args["IsMultiRegionTrail"] = entry["is_multi_region_trail"]
            c.create_trail(**args)
            report.add("trail", name, "created")
        except Exception as exc:
            report.add("trail", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``trails`` from the emulator."""
    out: list[dict[str, Any]] = []
    for t in _trails(c):
        entry: dict[str, Any] = {"name": t.get("Name", "")}
        if t.get("S3BucketName"):
            entry["s3_bucket"] = t["S3BucketName"]
        if t.get("S3KeyPrefix"):
            entry["s3_prefix"] = t["S3KeyPrefix"]
        if t.get("SnsTopicName"):
            entry["sns_topic"] = t["SnsTopicName"]
        if t.get("IncludeGlobalServiceEvents") is not None:
            entry["include_global_service_events"] = t["IncludeGlobalServiceEvents"]
        if t.get("IsMultiRegionTrail") is not None:
            entry["is_multi_region_trail"] = t["IsMultiRegionTrail"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("cloudtrail", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """CloudTrail trails are not imported from real accounts."""
    return []


SERVICE = Service(
    name="cloudtrail",
    label="CloudTrail trails",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("trail", names),
    completions={"trail": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="trails",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
