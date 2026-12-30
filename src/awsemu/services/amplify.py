"""AWS Amplify (v0.18).

Apps and branches. Score 83.3%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _apps(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_apps", "apps")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Amplify apps by name."""
    return sorted(a.get("name", "") for a in _apps(c))


def details(port: int, name: str) -> Any:
    """The app by name."""
    c = clients.client("amplify", port)
    for a in _apps(c):
        if a.get("name") == name:
            return a
    raise RuntimeErrorWithHint(f"no Amplify app '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:amplify:REGION:ACCOUNT:apps/ID``."""
    if a.kind == "apps" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Amplify app in {full}")


SERVICE = Service(
    name="amplify",
    label="Amplify apps",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("app", names),
    completions={"app": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
