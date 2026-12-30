"""AWS CodeBuild (v0.17).

Projects and builds. Check first whether builds actually execute.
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """CodeBuild projects by name: created once, never changed or deleted."""
    c = clients.client("codebuild", port)
    for entry in seed.section("codebuild_projects"):
        name = entry["name"]
        try:
            existing = next((p for p in _projects(c) if p == name), None)
            if existing:
                report.add("codebuild project", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("source"):
                args["Source"] = entry["source"]
            if entry.get("artifacts"):
                args["Artifacts"] = entry["artifacts"]
            if entry.get("cache"):
                args["Cache"] = entry["cache"]
            if entry.get("environment"):
                args["Environment"] = entry["environment"]
            if entry.get("service_role"):
                args["ServiceRole"] = entry["service_role"]
            if entry.get("timeout_in_minutes") is not None:
                args["TimeoutInMinutes"] = entry["timeout_in_minutes"]
            if entry.get("queued_timeout_in_minutes") is not None:
                args["QueuedTimeoutInMinutes"] = entry["queued_timeout_in_minutes"]
            if entry.get("encryption_key"):
                args["EncryptionKey"] = entry["encryption_key"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_project(**args)
            report.add("codebuild project", name, "created")
        except Exception as exc:
            report.add("codebuild project", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``codebuild_projects`` from the emulator."""
    out: list[dict[str, Any]] = []
    for p in _projects(c):
        entry: dict[str, Any] = {"name": p}
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("codebuild", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """CodeBuild projects are not imported from real accounts."""
    return []


SERVICE = Service(
    name="codebuild",
    label="CodeBuild projects",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("project", names),
    completions={"project": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="codebuild_projects",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
