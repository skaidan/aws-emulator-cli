"""Amazon EFS (v0.17).

File systems. Score 94.9%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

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


SERVICE = Service(
    name="efs",
    label="EFS file systems",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("file-system", names),
    completions={"file-system": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
