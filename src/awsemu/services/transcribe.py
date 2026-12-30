"""Amazon Transcribe (v0.18).

Transcription jobs. Score 91.2%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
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


SERVICE = Service(
    name="transcribe",
    label="Transcribe transcription jobs",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("transcription-job", names),
    completions={"transcription-job": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
