"""AWS Location Service (v0.18).

Places, routes and maps. Score: places 96.3%, routes 86.5%, maps 64.3%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _place_indexes(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_place_indexes", "Entries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Location Service place indexes by name."""
    return sorted(e.get("PlaceIndexName", "") for e in _place_indexes(c))


def details(port: int, name: str) -> Any:
    """The place index by name."""
    c = clients.client("location", port)
    for e in _place_indexes(c):
        if e.get("PlaceIndexName") == name:
            return e
    raise RuntimeErrorWithHint(f"no Location Service place index '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:geo:REGION:ACCOUNT:place-index/NAME``."""
    if a.kind == "place-index" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Location Service place index in {full}")


SERVICE = Service(
    name="geo",
    alias="location-service",
    label="Location Service place indexes",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("place-index", names),
    completions={"place-index": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
