"""Amazon Transcribe (v0.18).

Transcription jobs. Score 91.2%.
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


def _transcription_jobs(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_transcription_jobs", "TranscriptionJobSummaries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Transcribe transcription jobs by name."""
    return sorted(j.get("TranscriptionJobName", "") for j in _transcription_jobs(c))


def details(port: int, name: str) -> Any:
    """The transcription job by name."""
    c = clients.client("transcribe", port)
    for j in _transcription_jobs(c):
        if j.get("TranscriptionJobName") == name:
            return j
    raise RuntimeErrorWithHint(f"no Transcribe job '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:transcribe:REGION:ACCOUNT:transcription-job/NAME``."""
    if a.kind == "transcription-job" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Transcribe job in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Transcribe transcription jobs by name: created once, never changed or deleted."""
    c = clients.client("transcribe", port)
    for entry in seed.section("transcribe_transcription_jobs"):
        name = entry["name"]
        try:
            existing = next((j for j in _transcription_jobs(c) if j.get("TranscriptionJobName") == name), None)
            if existing:
                report.add("transcribe job", name, "unchanged")
                continue
            args: dict[str, Any] = {"TranscriptionJobName": name}
            if entry.get("language_code"):
                args["LanguageCode"] = entry["language_code"]
            if entry.get("media_format"):
                args["MediaFormat"] = entry["media_format"]
            if entry.get("media"):
                args["Media"] = entry["media"]
            if entry.get("output_bucket_name"):
                args["OutputBucketName"] = entry["output_bucket_name"]
            if entry.get("output_key"):
                args["OutputKey"] = entry["output_key"]
            if entry.get("model_name"):
                args["ModelName"] = entry["model_name"]
            c.start_transcription_job(**args)
            report.add("transcribe job", name, "created")
        except Exception as exc:
            report.add("transcribe job", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``transcribe_transcription_jobs`` from the emulator."""
    out: list[dict[str, Any]] = []
    for j in _transcription_jobs(c):
        entry: dict[str, Any] = {"name": j.get("TranscriptionJobName", "")}
        if j.get("LanguageCode"):
            entry["language_code"] = j["LanguageCode"]
        if j.get("MediaFormat"):
            entry["media_format"] = j["MediaFormat"]
        if j.get("TranscriptionJobStatus"):
            entry["transcription_job_status"] = j["TranscriptionJobStatus"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("transcribe", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Transcribe transcription jobs are not imported from real accounts."""
    return []


SERVICE = Service(
    name="transcribe",
    label="Transcribe transcription jobs",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("transcription-job", names),
    completions={"transcription-job": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="transcribe_transcription_jobs",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
