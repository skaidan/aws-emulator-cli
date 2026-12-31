"""AWS Polly (v0.17).

Score 96.9%. No real TTS model runs locally; the emulator answers with shaped
responses. Use it to test request shapes, error handling and retries with
proxy faults.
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


def _voices(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_voices", "Voices")


def names(c: Any) -> list[str]:
    """Polly voices."""
    return sorted(v.get("Name", "") for v in _voices(c))


def details(port: int, name: str) -> Any:
    """The voice by name."""
    c = clients.client("polly", port)
    for v in _voices(c):
        if v.get("Name") == name:
            return c.describe_voice(VoiceId=name)["Voice"]
    raise RuntimeErrorWithHint(f"no Polly voice '{name}'", "List them with 'awsemu polly ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:polly:REGION:ACCOUNT:voice/NAME``."""
    if a.kind == "voice" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Polly voice in {full}", "Use arn:aws:polly:REGION:ACCOUNT:voice/NAME.")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Polly voices are not created; they are built-in. This is a no-op."""
    for entry in seed.section("polly_voices"):
        report.add("polly voice", entry.get("name", ""), "unchanged", "Polly voices are built-in and cannot be created")


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("polly", port)
    for v in _voices(c):
        entry: dict[str, Any] = {"name": v.get("Name", "")}
        if v.get("LanguageCode"):
            entry["language_code"] = v["LanguageCode"]
        if v.get("Gender"):
            entry["gender"] = v["Gender"]
        if v.get("SupportedEngines"):
            entry["supported_engines"] = v["SupportedEngines"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Polly voices are not imported from real accounts (they are built-in)."""
    return []


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Cost for Polly operations."""
    op = call.get("operation", "")
    # SynthesizeSpeech is the main billed operation
    if op in ("SynthesizeSpeech", "StartSpeechSynthesisTask", "DescribeVoices", "DescribeVoice"):
        return [("polly.request", 1)]
    return []


def watch(c: Any) -> dict[tuple[str, str], int | None]:
    """Snapshot of Polly voices."""
    return {("voice", n): None for n in names(c)}


SERVICE = Service(
    name="polly",
    label="Polly voices",
    names=names,
    details=details,
    describe=describe,
    watch=watch,
    completions={"voice": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="polly_voices",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
