"""AWS Backup (v0.17).

Backup vaults and recovery points. Score 69.4%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _backup_vaults(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_backup_vaults", "BackupVaultList")


def names(c: Any) -> list[str]:
    """Backup vaults by name."""
    return sorted(v.get("BackupVaultName", "") for v in _backup_vaults(c))


def details(port: int, name: str) -> Any:
    """The vault by name."""
    c = clients.client("backup", port)
    for v in _backup_vaults(c):
        if v.get("BackupVaultName") == name:
            return v
    raise RuntimeErrorWithHint(f"no Backup vault '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:backup:REGION:ACCOUNT:backup-vault:NAME``."""
    if a.kind == "backup-vault" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Backup vault in {full}")


SERVICE = Service(
    name="backup",
    label="Backup vaults",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("backup-vault", names),
    completions={"backup-vault": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
