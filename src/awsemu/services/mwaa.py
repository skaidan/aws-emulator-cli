"""Amazon MWAA (v0.17).

Environments. Score 100%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _environments(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_environments", "Environments")


def names(c: Any) -> list[str]:
    """MWAA environments by name."""
    return sorted(e.get("Name", "") for e in _environments(c))


def details(port: int, name: str) -> Any:
    """The environment by name."""
    c = clients.client("mwaa", port)
    for e in _environments(c):
        if e.get("Name") == name:
            return e
    raise RuntimeErrorWithHint(f"no MWAA environment '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:airflow:REGION:ACCOUNT:environment/NAME``."""
    if a.kind == "environment" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no MWAA environment in {full}")


SERVICE = Service(
    name="mwaa",
    label="MWAA environments",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("environment", names),
    completions={"environment": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
