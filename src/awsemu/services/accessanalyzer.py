"""AWS IAM Access Analyzer (v0.18).

Analyzers. Score 85.7%.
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """IAM Access Analyzer analyzers by name: created once, never changed or deleted."""
    c = clients.client("accessanalyzer", port)
    for entry in seed.section("iam_access_analyzers"):
        name = entry["name"]
        try:
            existing = next((a for a in _analyzers(c) if a.get("name") == name), None)
            if existing:
                report.add("access analyzer", name, "unchanged")
                continue
            args: dict[str, Any] = {"analyzerName": name, "type": entry.get("type", "ACCOUNT")}
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_analyzer(**args)
            report.add("access analyzer", name, "created")
        except Exception as exc:
            report.add("access analyzer", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``iam_access_analyzers`` from the emulator."""
    out: list[dict[str, Any]] = []
    for a in _analyzers(c):
        entry: dict[str, Any] = {"name": a.get("name", "")}
        if a.get("type"):
            entry["type"] = a["type"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("accessanalyzer", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """IAM Access Analyzer analyzers are not imported from real accounts."""
    return []


SERVICE = Service(
    name="accessanalyzer",
    alias="iam-access-analyzer",
    arn="access-analyzer",
    label="IAM Access Analyzer analyzers",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("analyzer", names),
    completions={"analyzer": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="iam_access_analyzers",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
