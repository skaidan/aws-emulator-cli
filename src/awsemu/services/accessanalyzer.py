"""AWS IAM Access Analyzer (v0.18).

Analyzers and findings. Score 85.7%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _analyzers(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_analyzers", "analyzers")


def names(c: Any) -> list[str]:
    """Access Analyzer analyzers by name."""
    return sorted(a.get("name", "") for a in _analyzers(c))


def details(port: int, name: str) -> Any:
    """The analyzer by name."""
    c = clients.client("accessanalyzer", port)
    for a in _analyzers(c):
        if a.get("name") == name:
            return a
    raise RuntimeErrorWithHint(f"no Access Analyzer analyzer '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:access-analyzer:REGION:ACCOUNT:analyzer/NAME``."""
    if a.kind == "analyzer" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Access Analyzer analyzer in {full}")


SERVICE = Service(
    name="accessanalyzer",
    alias="iam-access-analyzer",
    label="IAM Access Analyzer analyzers",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("analyzer", names),
    completions={"analyzer": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
