"""AWS Translate (v0.17).

Score 60.0%. No real translation model runs locally; the emulator answers with
shaped responses. Use it to test request shapes, error handling and retries.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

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


SERVICE = Service(
    name="translate",
    label="Translate custom terminologies",
    names=names,
    details=details,
    seed_section="not yet",
    missing={
        "describe": "not yet",
        "watch": "not yet",
        "completions": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
