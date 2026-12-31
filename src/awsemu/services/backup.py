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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Backup vaults by name: created once, never changed or deleted."""
    c = clients.client("backup", port)
    for entry in seed.section("backup_vaults"):
        name = entry["name"]
        try:
            existing = next((v for v in _backup_vaults(c) if v.get("BackupVaultName") == name), None)
            if existing:
                report.add("backup vault", name, "unchanged")
                continue
            args: dict[str, Any] = {"BackupVaultName": name}
            if entry.get("backup_vault_tags"):
                args["BackupVaultTags"] = entry["backup_vault_tags"]
            if entry.get("encryption_key_arn"):
                args["EncryptionKeyArn"] = entry["encryption_key_arn"]
            c.create_backup_vault(**args)
            report.add("backup vault", name, "created")
        except Exception as exc:
            report.add("backup vault", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``backup_vaults`` from the emulator."""
    out: list[dict[str, Any]] = []
    for v in _backup_vaults(c):
        entry: dict[str, Any] = {"name": v.get("BackupVaultName", "")}
        if v.get("BackupVaultArn"):
            entry["arn"] = v["BackupVaultArn"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("backup", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Backup vaults are not imported from real accounts."""
    return []


SERVICE = Service(
    name="backup",
    label="Backup vaults",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("backup-vault", names),
    completions={"backup-vault": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="backup_vaults",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
