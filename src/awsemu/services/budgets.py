"""AWS Budgets (v0.17).

Budgets. Score 94.4%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _budgets(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "describe_budgets", "Budgets", AccountId="000000000000")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Budgets by name."""
    return sorted(b.get("BudgetName", "") for b in _budgets(c))


def details(port: int, name: str) -> Any:
    """The budget by name."""
    c = clients.client("budgets", port)
    for b in _budgets(c):
        if b.get("BudgetName") == name:
            return b
    raise RuntimeErrorWithHint(f"no Budget '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:budgets:REGION:ACCOUNT:budget/NAME``."""
    if a.kind == "budget" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Budget in {full}")


SERVICE = Service(
    name="budgets",
    label="Budgets",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("budget", names),
    completions={"budget": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
