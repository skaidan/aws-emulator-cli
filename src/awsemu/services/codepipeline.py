"""AWS CodePipeline (v0.17).

Pipelines. Check first whether pipeline runs actually execute.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _pipelines(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_pipelines", "pipelines")


def names(c: Any) -> list[str]:
    """CodePipeline pipelines by name."""
    return sorted(p.get("name", "") for p in _pipelines(c))


def details(port: int, name: str) -> Any:
    """The pipeline by name."""
    c = clients.client("codepipeline", port)
    try:
        return c.get_pipeline(name=name)["pipeline"]
    except Exception:
        raise RuntimeErrorWithHint(f"no CodePipeline pipeline '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:codepipeline:REGION:ACCOUNT:NAME``."""
    if a.kind == "pipeline" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CodePipeline pipeline in {full}")


SERVICE = Service(
    name="codepipeline",
    label="CodePipeline pipelines",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("pipeline", names),
    completions={"pipeline": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
