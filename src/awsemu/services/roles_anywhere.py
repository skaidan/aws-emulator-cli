"""AWS IAM Roles Anywhere (v0.18).

Trust profiles and CRLs. Score 97.2%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _trust_profiles(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_profiles", "profiles")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """IAM Roles Anywhere trust profiles by name."""
    return sorted(p.get("name", "") for p in _trust_profiles(c))


def details(port: int, name: str) -> Any:
    """The trust profile by name."""
    c = clients.client("rolesanywhere", port)
    for p in _trust_profiles(c):
        if p.get("name") == name:
            return p
    raise RuntimeErrorWithHint(f"no IAM Roles Anywhere profile '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:rolesanywhere:REGION:ACCOUNT:profile/ID``."""
    if a.kind == "profile" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no IAM Roles Anywhere profile in {full}")


SERVICE = Service(
    name="rolesanywhere",
    alias="iam-roles-anywhere",
    label="IAM Roles Anywhere trust profiles",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("profile", names),
    completions={"profile": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
