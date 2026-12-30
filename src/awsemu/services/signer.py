"""AWS Signer (v0.18).

Signing profiles. Score 91.8%.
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


def _signing_profiles(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_signing_profiles", "signingProfiles")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Signer signing profiles by name."""
    return sorted(p.get("profileName", "") for p in _signing_profiles(c))


def details(port: int, name: str) -> Any:
    """The signing profile by name."""
    c = clients.client("signer", port)
    for p in _signing_profiles(c):
        if p.get("profileName") == name:
            return p
    raise RuntimeErrorWithHint(f"no Signer signing profile '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:signer:REGION:ACCOUNT:/signing-profiles/NAME``."""
    if a.kind == "signing-profiles" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Signer signing profile in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Signer signing profiles by name: created once, never changed or deleted."""
    c = clients.client("signer", port)
    for entry in seed.section("signer_signing_profiles"):
        name = entry["name"]
        try:
            existing = next((p for p in _signing_profiles(c) if p.get("profileName") == name), None)
            if existing:
                report.add("signer signing profile", name, "unchanged")
                continue
            args: dict[str, Any] = {"profileName": name}
            if entry.get("platform"):
                args["platform"] = entry["platform"]
            if entry.get("signature_validity_period"):
                args["signatureValidityPeriod"] = entry["signature_validity_period"]
            c.put_signing_profile(**args)
            report.add("signer signing profile", name, "created")
        except Exception as exc:
            report.add("signer signing profile", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``signer_signing_profiles`` from the emulator."""
    out: list[dict[str, Any]] = []
    for p in _signing_profiles(c):
        entry: dict[str, Any] = {"name": p.get("profileName", "")}
        if p.get("platform"):
            entry["platform"] = p["platform"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("signer", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Signer signing profiles are not imported from real accounts."""
    return []


SERVICE = Service(
    name="signer",
    label="Signer signing profiles",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("signing-profile", names),
    completions={"signing-profile": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="signer_signing_profiles",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
