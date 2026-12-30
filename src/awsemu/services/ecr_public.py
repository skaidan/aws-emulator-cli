"""AWS ECR Public (v0.18).

Public repositories. Score 95.1%.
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """ECR Public repositories by name: created once, never changed or deleted."""
    c = clients.client("ecr-public", port)
    for entry in seed.section("ecr_public_repositories"):
        name = entry["name"]
        try:
            existing = next((r for r in _repositories(c) if r.get("repositoryName") == name), None)
            if existing:
                report.add("ecr public repository", name, "unchanged")
                continue
            args: dict[str, Any] = {"repositoryName": name}
            if entry.get("image_tag_mutability"):
                args["imageTagMutability"] = entry["image_tag_mutability"]
            if entry.get("image_scanning_configuration"):
                args["imageScanningConfiguration"] = entry["image_scanning_configuration"]
            c.create_repository(**args)
            report.add("ecr public repository", name, "created")
        except Exception as exc:
            report.add("ecr public repository", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``ecr_public_repositories`` from the emulator."""
    out: list[dict[str, Any]] = []
    for r in _repositories(c):
        entry: dict[str, Any] = {"name": r.get("repositoryName", "")}
        if r.get("imageTagMutability"):
            entry["image_tag_mutability"] = r["imageTagMutability"]
        if r.get("imageScanningConfiguration"):
            entry["image_scanning_configuration"] = r["imageScanningConfiguration"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("ecr-public", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """ECR Public repositories are not imported from real accounts."""
    return []


SERVICE = Service(
    name="ecr-public",
    alias="ecr-public",
    label="ECR Public repositories",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("repository", names),
    completions={"repository": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="ecr_public_repositories",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
