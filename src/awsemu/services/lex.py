"""AWS Lex v2 (v0.16, placeholder).

Models score 84.6%, runtime 100%. No real NLU runs locally; the emulator answers
with shaped responses. Use it to test request shapes, error handling and retries,
not real conversation understanding.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def _bots(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_bots", "botSummaries")


def names(c: Any) -> list[str]:
    """Lex v2 bots."""
    return unique_names([(b.get("botName", ""), str(b.get("botId", b.get("botName", "")))) for b in _bots(c)])


def details(port: int, name: str) -> Any:
    """The bot by name or id."""
    c = clients.client("lexv2-models", port)
    for b in _bots(c):
        if b.get("botName") == name or b.get("botId") == name:
            return c.describe_bot(botId=b["botId"])["bot"]
    raise RuntimeErrorWithHint(f"no Lex bot '{name}'", "List them with 'awsemu lex ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:lex:REGION:ACCOUNT:bot/ID``."""
    if a.kind == "bot" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Lex bot in {full}", "Use arn:aws:lex:REGION:ACCOUNT:bot/ID.")


SERVICE = Service(
    name="lexv2-models",
    alias="lex",
    arn="lex",
    label="Lex v2 bots",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("bot", names),
    completions={"bot": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet: Lex bots planned for v0.16 seeds",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
