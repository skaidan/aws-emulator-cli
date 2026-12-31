"""AWS Translate (v0.17).

Score 60.0%. No real translation model runs locally; the emulator answers with
shaped responses. Use it to test request shapes, error handling and retries.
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


def _terminology(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_terminologies", "TerminologyPropertiesList")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Translate custom terminologies."""
    return sorted(t.get("Name", "") for t in _terminology(c))


def details(port: int, name: str) -> Any:
    """The terminology by name."""
    c = clients.client("translate", port)
    for t in _terminology(c):
        if t.get("Name") == name:
            return c.get_terminology(Name=name)["TerminologyProperties"]
    raise RuntimeErrorWithHint(f"no Translate terminology '{name}'", "List them with 'awsemu translate ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:translate:REGION:ACCOUNT:terminology/NAME``."""
    if a.kind == "terminology" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Translate terminology in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Translate custom terminologies: created once, never changed or deleted."""
    c = clients.client("translate", port)
    for entry in seed.section("translate_terminologies"):
        name = entry["name"]
        try:
            existing = next((t for t in _terminology(c) if t.get("Name") == name), None)
            if existing:
                report.add("translate terminology", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name, "MergeStrategy": "OVERWRITE"}
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("direction"):
                args["Directionality"] = entry["direction"]
            if entry.get("encryption_key"):
                args["EncryptionKey"] = entry["encryption_key"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_terminology(**args)
            report.add("translate terminology", name, "created")
        except Exception as exc:
            report.add("translate terminology", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("translate", port)
    for t in _terminology(c):
        entry: dict[str, Any] = {"name": t.get("Name", "")}
        if t.get("Description"):
            entry["description"] = t["Description"]
        if t.get("Directionality"):
            entry["direction"] = t["Directionality"]
        if t.get("EncryptionKey"):
            entry["encryption_key"] = t["EncryptionKey"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Translate terminologies are not imported from real accounts."""
    return []


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Cost for Translate operations."""
    op = call.get("operation", "")
    # Text translation (billed per character)
    if op in ("TranslateText", "TranslateDocument", "CreateParallelData", "GetParallelData",
              "ListParallelData", "DeleteParallelData", "StartTextTranslationJob",
              "DescribeTextTranslationJob", "ListTextTranslationJobs", "StopTextTranslationJob"):
        return [("translate.request", 1)]
    # Terminology operations
    if op in ("CreateTerminology", "GetTerminology", "ListTerminologies", "DeleteTerminology",
              "UpdateTerminology", "ImportTerminology"):
        return [("translate.request", 1)]
    return []


def watch(c: Any) -> dict[tuple[str, str], int | None]:
    """Snapshot of Translate terminologies."""
    return {("terminology", n): None for n in names(c)}


SERVICE = Service(
    name="translate",
    label="Translate custom terminologies",
    names=names,
    details=details,
    describe=describe,
    watch=watch,
    completions={"terminology": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="translate_terminologies",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
