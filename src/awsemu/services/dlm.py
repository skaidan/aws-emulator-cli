"""AWS Data Lifecycle Manager (v0.17).

Lifecycle policies. Score 97.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _policies(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "get_lifecycle_policies", "Policies")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """DLM policies by id."""
    return sorted(p.get("PolicyId", "") for p in _policies(c))


def details(port: int, name: str) -> Any:
    """The policy by id."""
    c = clients.client("dlm", port)
    for p in _policies(c):
        if p.get("PolicyId") == name:
            return p
    raise RuntimeErrorWithHint(f"no DLM policy '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:dlm:REGION:ACCOUNT:policy/ID``."""
    if a.kind == "policy" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no DLM policy in {full}")


SERVICE = Service(
    name="dlm",
    label="DLM lifecycle policies",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("policy", names),
    completions={"policy": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
