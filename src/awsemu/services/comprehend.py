"""AWS Comprehend (v0.17).

Score 81.0%. No real NLP model runs locally; the emulator answers with shaped
responses. Use it to test request shapes, error handling and retries, not real
conversation understanding.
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


def _entities(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_entity_recognizers", "EntityRecognizerPropertiesList")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Comprehend entity recognizers."""
    return sorted(r.get("RecognizerName", "") for r in _entities(c))


def details(port: int, name: str) -> Any:
    """The recognizer by name."""
    c = clients.client("comprehend", port)
    for r in _entities(c):
        if r.get("RecognizerName") == name:
            return c.describe_entity_recognizer(EntityRecognizerArn=r["RecognizerArn"])
    raise RuntimeErrorWithHint(f"no Comprehend recognizer '{name}'", "List them with 'awsemu comprehend ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:comprehend:REGION:ACCOUNT:entity-recognizer/NAME``."""
    if a.kind == "entity-recognizer" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Comprehend recognizer in {full}", "Use arn:aws:comprehend:REGION:ACCOUNT:entity-recognizer/NAME.")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Comprehend entity recognizers are not created; they are built-in. This is a no-op."""
    for entry in seed.section("comprehend_entity_recognizers"):
        report.add("comprehend recognizer", entry.get("name", ""), "unchanged", "Comprehend recognizers are not created via seeds")


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("comprehend", port)
    for r in _entities(c):
        entry: dict[str, Any] = {"name": r.get("RecognizerName", "")}
        if r.get("RecognizerArn"):
            entry["recognizer_arn"] = r["RecognizerArn"]
        if r.get("LanguageCode"):
            entry["language_code"] = r["LanguageCode"]
        if r.get("Status"):
            entry["status"] = r["Status"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Comprehend entity recognizers are not imported from real accounts."""
    return []


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Cost for Comprehend operations."""
    op = call.get("operation", "")
    # Analysis operations (billed per 100 chars, min 300 chars)
    if op in ("DetectEntities", "DetectKeyPhrases", "DetectSentiment", "DetectSyntax",
              "DetectDominantLanguage", "DetectTargetedSentiment", "DetectPiiEntities"):
        return [("comprehend.request", 1)]
    # Custom classifier/recognizer operations
    if op in ("CreateEntityRecognizer", "DescribeEntityRecognizer", "ListEntityRecognizers",
              "DeleteEntityRecognizer", "StartEntityRecognizerTrainingJob",
              "CreateDocumentClassifier", "DescribeDocumentClassifier", "ListDocumentClassifiers",
              "DeleteDocumentClassifier", "StartDocumentClassifierTrainingJob",
              "ClassifyDocument", "StartEntitiesDetectionJob", "StartKeyPhrasesDetectionJob",
              "StartSentimentDetectionJob", "StartPiiEntitiesDetectionJob", "StartTargetedSentimentDetectionJob"):
        return [("comprehend.request", 1)]
    return []


def watch(c: Any) -> dict[tuple[str, str], int | None]:
    """Snapshot of Comprehend entity recognizers."""
    return {("entity-recognizer", n): None for n in names(c)}


SERVICE = Service(
    name="comprehend",
    label="Comprehend entity recognizers",
    names=names,
    details=details,
    describe=describe,
    watch=watch,
    completions={"entity-recognizer": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="comprehend_entity_recognizers",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
