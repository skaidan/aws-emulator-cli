"""AWS Private CA (v0.17).

Certificate authorities. Score 99.3%.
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


def _certificate_authorities(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_certificate_authorities", "CertificateAuthorities")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Private CA certificate authorities by ARN."""
    return sorted(ca.get("Arn", "") for ca in _certificate_authorities(c))


def details(port: int, name: str) -> Any:
    """The certificate authority by ARN."""
    c = clients.client("acm-pca", port)
    for ca in _certificate_authorities(c):
        if ca.get("Arn") == name:
            return ca
    raise RuntimeErrorWithHint(f"no Private CA '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:acm-pca:REGION:ACCOUNT:certificate-authority/ID``."""
    if a.kind == "certificate-authority" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Private CA in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Private CA certificate authorities by ARN: created once, never changed or deleted."""
    c = clients.client("acm-pca", port)
    for entry in seed.section("private_ca_certificate_authorities"):
        name = entry["name"]
        try:
            existing = next((ca for ca in _certificate_authorities(c) if ca.get("Arn") == name), None)
            if existing:
                report.add("private ca certificate authority", name, "unchanged")
                continue
            args: dict[str, Any] = {"CertificateAuthorityType": entry.get("type", "ROOT")}
            if entry.get("certificate_authority_configuration"):
                args["CertificateAuthorityConfiguration"] = entry["certificate_authority_configuration"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_certificate_authority(**args)
            report.add("private ca certificate authority", name, "created")
        except Exception as exc:
            report.add("private ca certificate authority", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``private_ca_certificate_authorities`` from the emulator."""
    out: list[dict[str, Any]] = []
    for ca in _certificate_authorities(c):
        entry: dict[str, Any] = {"name": ca.get("Arn", "")}
        if ca.get("Type"):
            entry["type"] = ca["Type"]
        if ca.get("Status"):
            entry["status"] = ca["Status"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("acm-pca", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Private CA certificate authorities are not imported from real accounts."""
    return []


SERVICE = Service(
    name="acm-pca",
    alias="private-ca",
    label="Private CA certificate authorities",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("certificate-authority", names),
    completions={"certificate-authority": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="private_ca_certificate_authorities",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
