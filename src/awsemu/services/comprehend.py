"""AWS Comprehend (v0.16, placeholder).

Score 81.0%. No real NLP model runs locally; the emulator answers with shaped
responses. Use it to test request shapes, error handling and retries.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..errors import RuntimeErrorWithHint
from . import COMPLETE_MAX, Service, names_snapshot, pages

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


SERVICE = Service(
    name="comprehend",
    label="Comprehend entity recognizers",
    names=names,
    details=details,
    watch=names_snapshot("recognizer", names),
    completions={"recognizer": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "describe": "not yet",
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
