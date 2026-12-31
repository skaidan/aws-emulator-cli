"""Amazon EFS (v0.17).

File systems. Score 94.9%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages
from ..seeding import Report

if TYPE_CHECKING:
    from ..seeding import Report


def _file_systems(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_file_systems", "FileSystems")


def names(c: Any) -> list[str]:
    """EFS file systems by id."""
    return sorted(fs.get("FileSystemId", "") for fs in _file_systems(c))


def details(port: int, name: str) -> Any:
    """The file system by id."""
    c = clients.client("efs", port)
    for fs in _file_systems(c):
        if fs.get("FileSystemId") == name:
            return fs
    raise RuntimeErrorWithHint(f"no EFS file system '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:elasticfilesystem:REGION:ACCOUNT:file-system/ID``."""
    if a.kind == "file-system" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no EFS file system in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """EFS file systems: created once, never changed or deleted."""
    c = clients.client("efs", port)
    for entry in seed.section("efs_file_systems"):
        fs_id = entry.get("file_system_id") or entry.get("creation_token")
        if not fs_id:
            report.add("efs file system", "<missing id>", "failed", "file_system_id or creation_token required")
            continue
        try:
            existing = next((fs for fs in _file_systems(c) if fs.get("FileSystemId") == fs_id), None)
            if existing:
                report.add("efs file system", fs_id, "unchanged")
                continue
            args: dict[str, Any] = {}
            if entry.get("creation_token"):
                args["CreationToken"] = entry["creation_token"]
            if entry.get("performance_mode"):
                args["PerformanceMode"] = entry["performance_mode"]
            if entry.get("encrypted") is not None:
                args["Encrypted"] = entry["encrypted"]
            if entry.get("throughput_mode"):
                args["ThroughputMode"] = entry["throughput_mode"]
            if entry.get("provisioned_throughput"):
                args["ProvisionedThroughputInMibps"] = entry["provisioned_throughput"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_file_system(**args)
            report.add("efs file system", fs_id, "created")
        except Exception as exc:
            report.add("efs file system", fs_id, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("efs", port)
    for fs in _file_systems(c):
        entry: dict[str, Any] = {"file_system_id": fs.get("FileSystemId", "")}
        if fs.get("CreationToken"):
            entry["creation_token"] = fs["CreationToken"]
        if fs.get("PerformanceMode"):
            entry["performance_mode"] = fs["PerformanceMode"]
        if fs.get("Encrypted") is not None:
            entry["encrypted"] = fs["Encrypted"]
        if fs.get("ThroughputMode"):
            entry["throughput_mode"] = fs["ThroughputMode"]
        if fs.get("ProvisionedThroughputInMibps"):
            entry["provisioned_throughput"] = fs["ProvisionedThroughputInMibps"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """EFS file systems are not imported from real accounts."""
    return []


SERVICE = Service(
    name="efs",
    arn="elasticfilesystem",
    label="EFS file systems",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("file-system", names),
    completions={"file-system": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="efs_file_systems",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
