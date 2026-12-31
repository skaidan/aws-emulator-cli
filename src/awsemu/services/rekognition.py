"""AWS Rekognition (v0.17).

Score 77.4%. No real CV model runs locally; the emulator answers with shaped
responses. Use it to test request shapes, error handling and retries.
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


def _collections(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_collections", "CollectionIds")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Rekognition collections."""
    return sorted(_collections(c))


def details(port: int, name: str) -> Any:
    """The collection by id."""
    c = clients.client("rekognition", port)
    if name in _collections(c):
        return c.describe_collection(CollectionId=name)
    raise RuntimeErrorWithHint(f"no Rekognition collection '{name}'", "List them with 'awsemu rekognition ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:rekognition:REGION:ACCOUNT:collection/ID``."""
    if a.kind == "collection" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Rekognition collection in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Rekognition collections: created once, never changed or deleted."""
    c = clients.client("rekognition", port)
    for entry in seed.section("rekognition_collections"):
        name = entry["name"]
        try:
            existing = next((c for c in _collections(c) if c == name), None)
            if existing:
                report.add("rekognition collection", name, "unchanged")
                continue
            c.create_collection(CollectionId=name)
            if entry.get("tags"):
                c.tag_resource(ResourceArn=f"arn:aws:rekognition:us-east-1:000000000000:collection/{name}", Tags=entry["tags"])
            report.add("rekognition collection", name, "created")
        except Exception as exc:
            report.add("rekognition collection", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("rekognition", port)
    for name in _collections(c):
        try:
            desc = c.describe_collection(CollectionId=name)
            entry: dict[str, Any] = {"name": name}
            if desc.get("Tags"):
                entry["tags"] = desc["Tags"]
            out.append(entry)
        except Exception:
            pass
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Rekognition collections are not imported from real accounts."""
    return []


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Cost for Rekognition operations."""
    op = call.get("operation", "")
    # Image analysis operations (billed per image)
    if op in ("DetectFaces", "DetectLabels", "DetectModerationLabels", "DetectProtectiveEquipment",
              "DetectText", "CompareFaces", "RecognizeCelebrities", "SearchFaces", "SearchFacesByImage",
              "IndexFaces", "GetCelebrityInfo", "GetFaceDetection", "GetFaceSearch", "GetLabelDetection",
              "GetPersonTracking", "GetSegmentDetection", "GetTextDetection", "StartFaceDetection",
              "StartFaceSearch", "StartLabelDetection", "StartPersonTracking", "StartSegmentDetection",
              "StartStreamProcessor", "StopStreamProcessor", "DescribeStreamProcessor"):
        return [("rekognition.image", 1)]
    # Collection operations
    if op in ("CreateCollection", "DescribeCollection", "ListCollections", "DeleteCollection"):
        return [("rekognition.image", 1)]
    return []


def watch(c: Any) -> dict[tuple[str, str], int | None]:
    """Snapshot of Rekognition collections."""
    return {("collection", n): None for n in names(c)}


SERVICE = Service(
    name="rekognition",
    label="Rekognition collections",
    names=names,
    details=details,
    describe=describe,
    watch=watch,
    completions={"collection": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="rekognition_collections",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
