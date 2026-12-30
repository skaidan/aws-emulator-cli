"""AWS Elastic Beanstalk (v0.17).

Applications and environments. Overview/describe and seeds.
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
    return pages(c, "describe_applications", "Applications")


def _environments(c: Any, app_name: str) -> list[dict[str, Any]]:
    try:
        return pages(c, "describe_environments", "Environments", ApplicationName=app_name)
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Elastic Beanstalk applications by name."""
    return sorted(a.get("ApplicationName", "") for a in _applications(c))


def details(port: int, name: str) -> Any:
    """The application by name."""
    c = clients.client("elasticbeanstalk", port)
    for a in _applications(c):
        if a.get("ApplicationName") == name:
            return a
    raise RuntimeErrorWithHint(
        f"no Elastic Beanstalk application '{name}'", "List them with 'awsemu elastic-beanstalk ls'."
    )


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:elasticbeanstalk:REGION:ACCOUNT:application/NAME``."""
    if a.kind == "application" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Elastic Beanstalk application in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Elastic Beanstalk applications and environments by name: created once, never changed or deleted."""
    c = clients.client("elasticbeanstalk", port)
    for entry in seed.section("elasticbeanstalk_applications"):
        name = entry["name"]
        try:
            existing = next((a for a in _applications(c) if a.get("ApplicationName") == name), None)
            if existing:
                report.add("elasticbeanstalk application", name, "unchanged")
                continue
            c.create_application(ApplicationName=name)
            report.add("elasticbeanstalk application", name, "created")
        except Exception as exc:
            report.add("elasticbeanstalk application", name, "failed", clients.describe_error(exc))

    for entry in seed.section("elasticbeanstalk_environments"):
        app_name = entry["application_name"]
        env_name = entry["name"]
        try:
            existing = next((e for e in _environments(c, app_name) if e.get("EnvironmentName") == env_name), None)
            if existing:
                report.add("elasticbeanstalk environment", f"{app_name}/{env_name}", "unchanged")
                continue
            args: dict[str, Any] = {"ApplicationName": app_name, "EnvironmentName": env_name}
            if entry.get("solution_stack_name"):
                args["SolutionStackName"] = entry["solution_stack_name"]
            if entry.get("version_label"):
                args["VersionLabel"] = entry["version_label"]
            if entry.get("template_name"):
                args["TemplateName"] = entry["template_name"]
            if entry.get("tier"):
                args["Tier"] = entry["tier"]
            if entry.get("option_settings"):
                args["OptionSettings"] = entry["option_settings"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_environment(**args)
            report.add("elasticbeanstalk environment", f"{app_name}/{env_name}", "created")
        except Exception as exc:
            report.add("elasticbeanstalk environment", f"{app_name}/{env_name}", "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``elasticbeanstalk_applications`` and ``elasticbeanstalk_environments`` from the emulator."""
    out: list[dict[str, Any]] = []
    for a in _applications(c):
        entry: dict[str, Any] = {"name": a.get("ApplicationName", "")}
        if a.get("Description"):
            entry["description"] = a["Description"]
        out.append(entry)
    for a in _applications(c):
        for e in _environments(c, a.get("ApplicationName", "")):
            entry: dict[str, Any] = {
                "application_name": a.get("ApplicationName", ""),
                "name": e.get("EnvironmentName", ""),
            }
            if e.get("SolutionStackName"):
                entry["solution_stack_name"] = e["SolutionStackName"]
            if e.get("VersionLabel"):
                entry["version_label"] = e["VersionLabel"]
            if e.get("Status"):
                entry["status"] = e["Status"]
            out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("elasticbeanstalk", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Elastic Beanstalk resources are not imported from real accounts."""
    return []


SERVICE = Service(
    name="elasticbeanstalk",
    alias="elastic-beanstalk",
    label="Elastic Beanstalk applications and environments",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("application", names),
    completions={"application": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="elasticbeanstalk_applications",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
