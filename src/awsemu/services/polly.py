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
from ..errors import RuntimeErrorWithHint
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


SERVICE = Service(
    name="polly",
    label="Polly voices",
    names=names,
    details=details,
    seed_section="polly_voices",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"describe": "not yet", "watch": "not yet", "completions": "not yet", "cost": "not yet"},
)
