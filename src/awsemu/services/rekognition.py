"""AWS Rekognition (v0.16, placeholder).

Score 77.4%. No real CV model runs locally; the emulator answers with shaped
responses. Use it to test request shapes, error handling and retries.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..errors import RuntimeErrorWithHint
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _collections(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_collections", "CollectionIds")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Rekognition collections."""
    return sorted(_collections(c))


def details(port: int, name: str) -> Any:
    """The collection by id."""
    c = clients.client("rekognition", port)
    if name in _collections(c):
        return c.describe_collection(CollectionId=name)
    raise RuntimeErrorWithHint(f"no Rekognition collection '{name}'", "List them with 'awsemu rekognition ls'.")


SERVICE = Service(
    name="rekognition",
    label="Rekognition collections",
    names=names,
    details=details,
    watch=names_snapshot("collection", names),
    completions={"collection": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "describe": "not yet",
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
