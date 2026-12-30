"""Amazon ECR Public (v0.18).

Public repositories. Score 95.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _repositories(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "describe_repositories", "repositories")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """ECR Public repositories by name."""
    return sorted(r.get("repositoryName", "") for r in _repositories(c))


def details(port: int, name: str) -> Any:
    """The repository by name."""
    c = clients.client("ecr-public", port)
    for r in _repositories(c):
        if r.get("repositoryName") == name:
            return r
    raise RuntimeErrorWithHint(f"no ECR Public repository '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:ecr-public:REGION:ACCOUNT:repository/NAME``."""
    if a.kind == "repository" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no ECR Public repository in {full}")


SERVICE = Service(
    name="ecr-public",
    alias="ecr-public",
    label="ECR Public repositories",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("repository", names),
    completions={"repository": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
