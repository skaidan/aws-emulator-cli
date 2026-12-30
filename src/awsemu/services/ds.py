"""AWS Directory Service (v0.17).

Directories. Score 93.9%.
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


def _directories(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "describe_directories", "DirectoryDescriptions")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Directory Service directories by id."""
    return sorted(d.get("DirectoryId", "") for d in _directories(c))


def details(port: int, name: str) -> Any:
    """The directory by id."""
    c = clients.client("ds", port)
    for d in _directories(c):
        if d.get("DirectoryId") == name:
            return d
    raise RuntimeErrorWithHint(f"no Directory Service directory '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:ds:REGION:ACCOUNT:directory/ID``."""
    if a.kind == "directory" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Directory Service directory in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Directory Service directories by id: created once, never changed or deleted."""
    c = clients.client("ds", port)
    for entry in seed.section("directory_service_directories"):
        name = entry["name"]
        try:
            existing = next((d for d in _directories(c) if d.get("DirectoryId") == name), None)
            if existing:
                report.add("directory service directory", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("short_name"):
                args["ShortName"] = entry["short_name"]
            if entry.get("password"):
                args["Password"] = entry["password"]
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("size"):
                args["Size"] = entry["size"]
            if entry.get("vpc_settings"):
                args["VpcSettings"] = entry["vpc_settings"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_directory(**args)
            report.add("directory service directory", name, "created")
        except Exception as exc:
            report.add("directory service directory", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``directory_service_directories`` from the emulator."""
    out: list[dict[str, Any]] = []
    for d in _directories(c):
        entry: dict[str, Any] = {"name": d.get("DirectoryId", "")}
        if d.get("Name"):
            entry["name"] = d["Name"]
        if d.get("ShortName"):
            entry["short_name"] = d["ShortName"]
        if d.get("Description"):
            entry["description"] = d["Description"]
        if d.get("Size"):
            entry["size"] = d["Size"]
        if d.get("VpcSettings"):
            entry["vpc_settings"] = d["VpcSettings"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("ds", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Directory Service directories are not imported from real accounts."""
    return []


SERVICE = Service(
    name="ds",
    alias="directory-service",
    label="Directory Service directories",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("directory", names),
    completions={"directory": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="directory_service_directories",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
