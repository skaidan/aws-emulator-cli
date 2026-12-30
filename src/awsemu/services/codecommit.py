"""AWS CodeCommit (v0.17).

Repositories. Overview/describe, seeds, snapshot and watch support.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """CodeCommit repositories by name: created once, never changed or deleted."""
    c = clients.client("codecommit", port)
    for entry in seed.section("codecommit_repositories"):
        name = entry["name"]
        try:
            existing = next((r for r in _repositories(c) if r.get("repositoryName") == name), None)
            if existing:
                report.add("codecommit repository", name, "unchanged")
                continue
            c.create_repository(repositoryName=name)
            report.add("codecommit repository", name, "created")
        except Exception as exc:
            report.add("codecommit repository", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``codecommit_repositories`` from the emulator."""
    out: list[dict[str, Any]] = []
    for r in _repositories(c):
        entry: dict[str, Any] = {"name": r.get("repositoryName", "")}
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("codecommit", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """CodeCommit repositories are not imported from real accounts."""
    return []


SERVICE = Service(
    name="codecommit",
    label="CodeCommit repositories",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("repository", names),
    completions={"repository": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="codecommit_repositories",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
