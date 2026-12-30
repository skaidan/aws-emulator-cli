"""AWS CodeDeploy (v0.17).

Applications and deployment groups.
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
    return pages(c, "list_applications", "applications")


def names(c: Any) -> list[str]:
    """CodeDeploy applications by name."""
    return sorted(_applications(c))


def details(port: int, name: str) -> Any:
    """The application by name."""
    c = clients.client("codedeploy", port)
    try:
        return c.get_application(applicationName=name)["application"]
    except Exception:
        raise RuntimeErrorWithHint(f"no CodeDeploy application '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:codedeploy:REGION:ACCOUNT:application:NAME``."""
    if a.kind == "application" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CodeDeploy application in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """CodeDeploy applications by name: created once, never changed or deleted."""
    c = clients.client("codedeploy", port)
    for entry in seed.section("codedeploy_applications"):
        name = entry["name"]
        try:
            existing = next((a for a in _applications(c) if a == name), None)
            if existing:
                report.add("codedeploy application", name, "unchanged")
                continue
            c.create_application(applicationName=name)
            report.add("codedeploy application", name, "created")
        except Exception as exc:
            report.add("codedeploy application", name, "failed", clients.describe_error(exc))

    for entry in seed.section("codedeploy_deployment_groups"):
        app_name = entry["application_name"]
        dg_name = entry["deployment_group_name"]
        try:
            existing = next((dg for dg in c.list_deployment_groups(applicationName=app_name)["deploymentGroups"] if dg == dg_name), None)
            if existing:
                report.add("codedeploy deployment group", f"{app_name}/{dg_name}", "unchanged")
                continue
            args: dict[str, Any] = {"applicationName": app_name, "deploymentGroupName": dg_name}
            if entry.get("deployment_config_name"):
                args["deploymentConfigName"] = entry["deployment_config_name"]
            if entry.get("ec2_tag_filters"):
                args["ec2TagFilters"] = entry["ec2_tag_filters"]
            if entry.get("on_premises_instance_tag_filters"):
                args["onPremisesInstanceTagFilters"] = entry["on_premises_instance_tag_filters"]
            if entry.get("auto_scaling_groups"):
                args["autoScalingGroups"] = entry["auto_scaling_groups"]
            if entry.get("service_role_arn"):
                args["serviceRoleArn"] = entry["service_role_arn"]
            c.create_deployment_group(**args)
            report.add("codedeploy deployment group", f"{app_name}/{dg_name}", "created")
        except Exception as exc:
            report.add("codedeploy deployment group", f"{app_name}/{dg_name}", "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``codedeploy_applications`` and ``codedeploy_deployment_groups`` from the emulator."""
    out: list[dict[str, Any]] = []
    for a in _applications(c):
        out.append({"name": a})
    for a in _applications(c):
        for dg in c.list_deployment_groups(applicationName=a)["deploymentGroups"]:
            out.append({"application_name": a, "deployment_group_name": dg})
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("codedeploy", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """CodeDeploy resources are not imported from real accounts."""
    return []


SERVICE = Service(
    name="codedeploy",
    label="CodeDeploy applications and deployment groups",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("application", names),
    completions={"application": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="codedeploy_applications",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
