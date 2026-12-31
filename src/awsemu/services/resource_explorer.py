"""AWS Resource Explorer (v0.18).

Search resources across accounts and regions. Score 92.6%.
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


def _indexes(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_indexes", "Indexes")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Resource Explorer indexes by ARN."""
    return sorted(i.get("Arn", "") for i in _indexes(c))


def details(port: int, name: str) -> Any:
    """The index by ARN."""
    c = clients.client("resource-explorer-2", port)
    for i in _indexes(c):
        if i.get("Arn") == name:
            return i
    raise RuntimeErrorWithHint(f"no Resource Explorer index '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:resource-explorer-2:REGION:ACCOUNT:index/ID``."""
    if a.kind == "index" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Resource Explorer index in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Resource Explorer indexes by ARN: created once, never changed or deleted."""
    c = clients.client("resource-explorer-2", port)
    for entry in seed.section("resource_explorer_indexes"):
        name = entry["name"]
        try:
            existing = next((i for i in _indexes(c) if i.get("Arn") == name), None)
            if existing:
                report.add("resource explorer index", name, "unchanged")
                continue
            args: dict[str, Any] = {}
            if entry.get("type"):
                args["type"] = entry["type"]
            if entry.get("client_token"):
                args["clientToken"] = entry["client_token"]
            c.create_index(**args)
            report.add("resource explorer index", name, "created")
        except Exception as exc:
            report.add("resource explorer index", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``resource_explorer_indexes`` from the emulator."""
    out: list[dict[str, Any]] = []
    for i in _indexes(c):
        entry: dict[str, Any] = {"name": i.get("Arn", "")}
        if i.get("type"):
            entry["type"] = i["type"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("resource-explorer-2", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Resource Explorer indexes are not imported from real accounts."""
    return []


SERVICE = Service(
    name="resource-explorer-2",
    alias="resource-explorer",
    arn="resource-explorer",
    label="Resource Explorer indexes",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("index", names),
    completions={"index": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="resource_explorer_indexes",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
