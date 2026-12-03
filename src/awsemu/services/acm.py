"""AWS Certificate Manager: certificates by domain (requested ones in seeds, never imported private keys)."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report

REQUESTED = "AMAZON_ISSUED"  # what RequestCertificate makes; "IMPORTED" ones come with a private key


def _summaries(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_certificates", "CertificateSummaryList")


def _id(summary: dict[str, Any]) -> str:
    return str(summary["CertificateArn"]).rsplit("/", 1)[-1]


def names(c: Any) -> list[str]:
    """The domains; the certificate id where two certificates have the same domain."""
    return unique_names([(s["DomainName"], _id(s)) for s in _summaries(c)])


def details(port: int, name: str) -> Any:
    """The certificate by domain or id, as ACM describes it (never the private key: ACM has no call for it)."""
    c = clients.client("acm", port)
    for s in _summaries(c):
        if name in (s["DomainName"], _id(s)):
            return c.describe_certificate(CertificateArn=s["CertificateArn"])["Certificate"]
    raise RuntimeErrorWithHint(f"no certificate '{name}'", "List them with 'awsemu overview -s acm'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:acm:REGION:ACCOUNT:certificate/ID``."""
    if a.kind == "certificate" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no certificate in {full}", "Use arn:aws:acm:REGION:ACCOUNT:certificate/ID.")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Certificates by domain: requested (DNS validation) when none has that domain; never changed or deleted."""
    c = clients.client("acm", port)
    for entry in seed.section("certificates"):
        domain = entry["domain"]
        try:
            if any(s["DomainName"] == domain for s in _summaries(c)):
                report.add("certificate", domain, "unchanged")
                continue
            ask: dict[str, Any] = {"DomainName": domain, "ValidationMethod": entry.get("validation", "DNS")}
            if entry.get("alternative_names"):
                ask["SubjectAlternativeNames"] = entry["alternative_names"]
            c.request_certificate(**ask)
            report.add("certificate", domain, "created")
        except Exception as exc:
            report.add("certificate", domain, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``certificates`` for those of ``c``: requested ones by domain; imported ones are left out."""
    out: dict[str, dict[str, Any]] = {}
    imported = 0
    for s in _summaries(c):
        if s.get("Type") != REQUESTED:
            imported += 1
            continue
        domain = s["DomainName"]
        others = [n for n in s.get("SubjectAlternativeNameSummaries", []) if n != domain]
        out.setdefault(domain, {"domain": domain, **({"alternative_names": others} if others else {})})
    if imported:
        notes.append(f"{imported} imported ACM certificates left out: private keys are never copied")
    return list(out.values())


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("acm", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``certificates`` of a real account (read-only): requested certificates, by domain."""
    return _entries(realaccount.client(sess, "acm"), opts.notes)


SERVICE = Service(
    name="acm",
    label="ACM certificates",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("certificate", names),
    completions={"certificate": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="certificates",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "public certificates are free, and the proxy's log of calls shows nothing to bill"},
)
