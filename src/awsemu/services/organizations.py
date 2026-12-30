"""AWS Organizations (v0.18).

Accounts, organizational units and policies. Score not separately rated.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _accounts(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_accounts", "Accounts")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Organizations accounts by name."""
    return sorted(a.get("Name", "") for a in _accounts(c))


def details(port: int, name: str) -> Any:
    """The account by name."""
    c = clients.client("organizations", port)
    for a in _accounts(c):
        if a.get("Name") == name:
            return a
    raise RuntimeErrorWithHint(f"no Organizations account '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:organizations::ACCOUNT:account/o-xxx/ACCOUNT_ID``."""
    if a.kind == "account" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Organizations account in {full}")


SERVICE = Service(
    name="organizations",
    label="Organizations accounts",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("account", names),
    completions={"account": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
