"""AWS Resource Explorer (v0.18).

Search resources across accounts and regions. Score 92.6%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _indexes(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_indexes", "Indexes")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Resource Explorer indexes by ARN."""
    return sorted(i.get("Arn", "") for i in _indexes(c))


def details(port: int, name: str) -> Any:
    """The index by ARN."""
    c = clients.client("resource-explorer-2", port)
    for i in _indexes(c):
        if i.get("Arn") == name:
            return i
    raise RuntimeErrorWithHint(f"no Resource Explorer index '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:resource-explorer-2:REGION:ACCOUNT:index/ID``."""
    if a.kind == "index" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Resource Explorer index in {full}")


SERVICE = Service(
    name="resource-explorer-2",
    alias="resource-explorer",
    label="Resource Explorer indexes",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("index", names),
    completions={"index": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
