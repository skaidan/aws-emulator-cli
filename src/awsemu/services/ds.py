"""AWS Directory Service (v0.17).

Directories. Score 93.9%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _directories(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "describe_directories", "DirectoryDescriptions")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Directory Service directories by id."""
    return sorted(d.get("DirectoryId", "") for d in _directories(c))


def details(port: int, name: str) -> Any:
    """The directory by id."""
    c = clients.client("ds", port)
    for d in _directories(c):
        if d.get("DirectoryId") == name:
            return d
    raise RuntimeErrorWithHint(f"no Directory Service directory '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:ds:REGION:ACCOUNT:directory/ID``."""
    if a.kind == "directory" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Directory Service directory in {full}")


SERVICE = Service(
    name="ds",
    alias="directory-service",
    label="Directory Service directories",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("directory", names),
    completions={"directory": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
