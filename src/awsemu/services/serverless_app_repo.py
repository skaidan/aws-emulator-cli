"""AWS Serverless Application Repository (v0.18).

Applications. Score 71.4%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _applications(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_applications", "Applications")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Serverless Application Repository applications by name."""
    return sorted(a.get("Name", "") for a in _applications(c))


def details(port: int, name: str) -> Any:
    """The application by name."""
    c = clients.client("serverlessrepo", port)
    for a in _applications(c):
        if a.get("Name") == name:
            return a
    raise RuntimeErrorWithHint(f"no Serverless Application Repository application '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:serverlessrepo:REGION:ACCOUNT:applications/NAME``."""
    if a.kind == "applications" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Serverless Application Repository application in {full}")


SERVICE = Service(
    name="serverlessrepo",
    alias="serverless-application-repository",
    label="Serverless Application Repository applications",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("application", names),
    completions={"application": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
