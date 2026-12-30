"""AWS IoT TwinMaker (v0.18).

Workspaces. Score 100%.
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


def _workspaces(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_workspaces", "workspaces")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """IoT TwinMaker workspaces by id."""
    return sorted(w.get("workspaceId", "") for w in _workspaces(c))


def details(port: int, name: str) -> Any:
    """The workspace by id."""
    c = clients.client("iottwinmaker", port)
    for w in _workspaces(c):
        if w.get("workspaceId") == name:
            return w
    raise RuntimeErrorWithHint(f"no IoT TwinMaker workspace '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:iottwinmaker:REGION:ACCOUNT:workspace/ID``."""
    if a.kind == "workspace" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no IoT TwinMaker workspace in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """IoT TwinMaker workspaces by id: created once, never changed or deleted."""
    c = clients.client("iottwinmaker", port)
    for entry in seed.section("iot_twinmaker_workspaces"):
        name = entry["name"]
        try:
            existing = next((w for w in _workspaces(c) if w.get("workspaceId") == name), None)
            if existing:
                report.add("iot twinmaker workspace", name, "unchanged")
                continue
            args: dict[str, Any] = {"workspaceId": name}
            if entry.get("role"):
                args["role"] = entry["role"]
            if entry.get("description"):
                args["description"] = entry["description"]
            if entry.get("group_policy"):
                args["groupPolicy"] = entry["group_policy"]
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_workspace(**args)
            report.add("iot twinmaker workspace", name, "created")
        except Exception as exc:
            report.add("iot twinmaker workspace", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``iot_twinmaker_workspaces`` from the emulator."""
    out: list[dict[str, Any]] = []
    for w in _workspaces(c):
        entry: dict[str, Any] = {"name": w.get("workspaceId", "")}
        if w.get("arn"):
            entry["arn"] = w["arn"]
        if w.get("status"):
            entry["status"] = w["status"]
        if w.get("creationDateTime"):
            entry["creation_date_time"] = str(w["creationDateTime"])
        if w.get("status"):
            entry["status"] = w["status"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("iottwinmaker", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """IoT TwinMaker workspaces are not imported from real accounts."""
    return []


SERVICE = Service(
    name="iottwinmaker",
    alias="iot-twinmaker",
    label="IoT TwinMaker workspaces",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("workspace", names),
    completions={"workspace": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="iot_twinmaker_workspaces",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
