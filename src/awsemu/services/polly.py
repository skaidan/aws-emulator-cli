"""AWS Polly (v0.16, placeholder).

Score 96.9%. No real TTS model runs locally; the emulator answers with shaped
responses. Use it to test request shapes, error handling and retries, not real
speech synthesis.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..errors import RuntimeErrorWithHint
from . import COMPLETE_MAX, Service, names_snapshot, pages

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


SERVICE = Service(
    name="polly",
    label="Polly voices",
    names=names,
    details=details,
    watch=names_snapshot("voice", names),
    completions={"voice": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "describe": "not yet",
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
