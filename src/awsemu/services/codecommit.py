"""AWS CodeCommit (v0.17).

Repositories. Overview/describe and seeds.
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
    return pages(c, "list_repositories", "repositories")


def names(c: Any) -> list[str]:
    """CodeCommit repositories by name."""
    return sorted(r.get("repositoryName", "") for r in _repositories(c))


def details(port: int, name: str) -> Any:
    """The repository by name."""
    c = clients.client("codecommit", port)
    try:
        return c.get_repository(repositoryName=name)["repositoryMetadata"]
    except Exception:
        raise RuntimeErrorWithHint(f"no CodeCommit repository '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:codecommit:REGION:ACCOUNT:NAME``."""
    if a.kind == "repository" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CodeCommit repository in {full}")


SERVICE = Service(
    name="codecommit",
    label="CodeCommit repositories",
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
