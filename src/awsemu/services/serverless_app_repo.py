"""AWS Serverless Application Repository (v0.18).

Applications. Score 71.4%.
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


def _applications(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_applications", "Applications")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Serverless Application Repository applications by name."""
    return sorted(a.get("Name", "") for a in _applications(c))


def details(port: int, name: str) -> Any:
    """The application by name."""
    c = clients.client("serverlessrepo", port)
    for a in _applications(c):
        if a.get("Name") == name:
            return a
    raise RuntimeErrorWithHint(f"no Serverless Application Repository application '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:serverlessrepo:REGION:ACCOUNT:applications/NAME``."""
    if a.kind == "applications" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Serverless Application Repository application in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Serverless Application Repository applications by name: created once, never changed or deleted."""
    c = clients.client("serverlessrepo", port)
    for entry in seed.section("serverless_application_repository_applications"):
        name = entry["name"]
        try:
            existing = next((a for a in _applications(c) if a.get("Name") == name), None)
            if existing:
                report.add("serverless app repo application", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("home_page_url"):
                args["HomePageUrl"] = entry["home_page_url"]
            if entry.get("labels"):
                args["labels"] = entry["labels"]
            if entry.get("readme_body"):
                args["ReadmeBody"] = entry["readme_body"]
            if entry.get("readme_url"):
                args["ReadmeUrl"] = entry["readme_url"]
            if entry.get("semantic_version"):
                args["SemanticVersion"] = entry["semantic_version"]
            if entry.get("source_code_url"):
                args["SourceCodeUrl"] = entry["source_code_url"]
            if entry.get("spdx_license_id"):
                args["SpdxLicenseId"] = entry["spdx_license_id"]
            if entry.get("template_url"):
                args["TemplateUrl"] = entry["template_url"]
            c.create_application(**args)
            report.add("serverless app repo application", name, "created")
        except Exception as exc:
            report.add("serverless app repo application", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``serverless_application_repository_applications`` from the emulator."""
    out: list[dict[str, Any]] = []
    for a in _applications(c):
        entry: dict[str, Any] = {"name": a.get("Name", "")}
        if a.get("Description"):
            entry["description"] = a["Description"]
        if a.get("HomePageUrl"):
            entry["home_page_url"] = a["HomePageUrl"]
        if a.get("labels"):
            entry["labels"] = a["labels"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("serverlessrepo", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Serverless Application Repository applications are not imported from real accounts."""
    return []


SERVICE = Service(
    name="serverlessrepo",
    alias="serverless-application-repository",
    label="Serverless Application Repository applications",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("application", names),
    completions={"application": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="serverless_application_repository_applications",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
