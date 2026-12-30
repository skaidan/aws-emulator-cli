"""AWS CodePipeline (v0.17).

Pipelines. Check first whether pipeline runs actually execute.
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """CodePipeline pipelines by name: created once, never changed or deleted."""
    c = clients.client("codepipeline", port)
    for entry in seed.section("codepipeline_pipelines"):
        name = entry["name"]
        try:
            existing = next((p for p in _pipelines(c) if p.get("name") == name), None)
            if existing:
                report.add("codepipeline pipeline", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("role_arn"):
                args["roleArn"] = entry["role_arn"]
            if entry.get("artifact_store"):
                args["artifactStore"] = entry["artifact_store"]
            if entry.get("stages"):
                args["stages"] = entry["stages"]
            if entry.get("version") is not None:
                args["version"] = entry["version"]
            c.create_pipeline(**args)
            report.add("codepipeline pipeline", name, "created")
        except Exception as exc:
            report.add("codepipeline pipeline", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``codepipeline_pipelines`` from the emulator."""
    out: list[dict[str, Any]] = []
    for p in _pipelines(c):
        entry: dict[str, Any] = {"name": p.get("name", "")}
        if p.get("roleArn"):
            entry["role_arn"] = p["roleArn"]
        if p.get("artifactStore"):
            entry["artifact_store"] = p["artifactStore"]
        if p.get("version") is not None:
            entry["version"] = p["version"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("codepipeline", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """CodePipeline pipelines are not imported from real accounts."""
    return []


SERVICE = Service(
    name="codepipeline",
    label="CodePipeline pipelines",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("pipeline", names),
    completions={"pipeline": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="codepipeline_pipelines",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
