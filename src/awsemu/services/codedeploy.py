"""AWS CodeDeploy (v0.17).

Applications and deployment groups.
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
    return pages(c, "list_applications", "applications")


def names(c: Any) -> list[str]:
    """CodeDeploy applications by name."""
    return sorted(_applications(c))


def details(port: int, name: str) -> Any:
    """The application by name."""
    c = clients.client("codedeploy", port)
    try:
        return c.get_application(applicationName=name)["application"]
    except Exception:
        raise RuntimeErrorWithHint(f"no CodeDeploy application '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:codedeploy:REGION:ACCOUNT:application:NAME``."""
    if a.kind == "application" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CodeDeploy application in {full}")


SERVICE = Service(
    name="codedeploy",
    label="CodeDeploy applications",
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
