"""AWS CodeArtifact (v0.17).

Domains and repositories.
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


def _domains(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_domains", "domains")
    except Exception:
        return []


def _repositories(c: Any, domain_name: str) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_repositories", "repositories", Domain=domain_name)
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """CodeArtifact domains by name."""
    return sorted(_domains(c))


def details(port: int, name: str) -> Any:
    """The domain by name."""
    c = clients.client("codeartifact", port)
    for d in _domains(c):
        if d.get("name") == name:
            return d
    raise RuntimeErrorWithHint(f"no CodeArtifact domain '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:codeartifact:REGION:ACCOUNT:domain/NAME``."""
    if a.kind == "domain" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CodeArtifact domain in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """CodeArtifact domains and repositories by name: created once, never changed or deleted."""
    c = clients.client("codeartifact", port)
    for entry in seed.section("codeartifact_domains"):
        name = entry["name"]
        try:
            existing = next((d for d in _domains(c) if d.get("name") == name), None)
            if existing:
                report.add("codeartifact domain", name, "unchanged")
                continue
            args: dict[str, Any] = {"domain": name}
            if entry.get("encryption_key"):
                args["EncryptionKey"] = entry["encryption_key"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_domain(**args)
            report.add("codeartifact domain", name, "created")
        except Exception as exc:
            report.add("codeartifact domain", name, "failed", clients.describe_error(exc))

    for entry in seed.section("codeartifact_repositories"):
        domain = entry["domain"]
        name = entry["name"]
        try:
            existing = next((r for r in _repositories(c, domain) if r.get("name") == name), None)
            if existing:
                report.add("codeartifact repository", f"{domain}/{name}", "unchanged")
                continue
            args: dict[str, Any] = {"domain": domain, "repositoryName": name}
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("upstreams"):
                args["Upstreams"] = entry["upstreams"]
            if entry.get("external_connections"):
                args["ExternalConnections"] = entry["external_connections"]
            c.create_repository(**args)
            report.add("codeartifact repository", f"{domain}/{name}", "created")
        except Exception as exc:
            report.add("codeartifact repository", f"{domain}/{name}", "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``codeartifact_domains`` and ``codeartifact_repositories`` from the emulator."""
    out: list[dict[str, Any]] = []
    for d in _domains(c):
        entry: dict[str, Any] = {"name": d.get("name", "")}
        if d.get("arn"):
            entry["arn"] = d["arn"]
        if d.get("encryptionKey"):
            entry["encryption_key"] = d["EncryptionKey"]
        out.append(entry)
    for d in _domains(c):
        for r in _repositories(c, d.get("name", "")):
            entry: dict[str, Any] = {"domain": d.get("name", ""), "name": r.get("name", "")}
            if r.get("description"):
                entry["description"] = r["Description"]
            if r.get("arn"):
                entry["arn"] = r["Arn"]
            out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("codeartifact", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """CodeArtifact domains and repositories are not imported from real accounts."""
    return []


SERVICE = Service(
    name="codeartifact",
    label="CodeArtifact domains and repositories",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("domain", names),
    completions={"domain": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="codeartifact_domains",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
