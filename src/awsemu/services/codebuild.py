"""AWS CodeBuild (v0.17).

Projects and builds. Check first whether builds actually execute.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _projects(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_projects", "projects")


def names(c: Any) -> list[str]:
    """CodeBuild projects by name."""
    return sorted(_projects(c))


def details(port: int, name: str) -> Any:
    """The project by name."""
    c = clients.client("codebuild", port)
    try:
        return c.batch_get_projects(names=[name])["projects"][0]
    except Exception:
        raise RuntimeErrorWithHint(f"no CodeBuild project '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:codebuild:REGION:ACCOUNT:project/NAME``."""
    if a.kind == "project" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CodeBuild project in {full}")


SERVICE = Service(
    name="codebuild",
    label="CodeBuild projects",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("project", names),
    completions={"project": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
