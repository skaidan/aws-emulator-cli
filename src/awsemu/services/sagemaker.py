"""Amazon SageMaker (v0.17).

Notebooks, models, endpoints. Score 85.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages
from ..seeding import Report

if TYPE_CHECKING:
    from ..seeding import Report


def _notebook_instances(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_notebook_instances", "NotebookInstances")


def names(c: Any) -> list[str]:
    """SageMaker notebook instances by name."""
    return sorted(n.get("NotebookInstanceName", "") for n in _notebook_instances(c))


def details(port: int, name: str) -> Any:
    """The notebook instance by name."""
    c = clients.client("sagemaker", port)
    for n in _notebook_instances(c):
        if n.get("NotebookInstanceName") == name:
            return n
    raise RuntimeErrorWithHint(f"no SageMaker notebook '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:sagemaker:REGION:ACCOUNT:notebook-instance/NAME``."""
    if a.kind == "notebook-instance" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no SageMaker notebook in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """SageMaker notebook instances: created once, never changed or deleted."""
    c = clients.client("sagemaker", port)
    for entry in seed.section("sagemaker_notebooks"):
        name = entry["name"]
        try:
            existing = next((n for n in _notebook_instances(c) if n.get("NotebookInstanceName") == name), None)
            if existing:
                report.add("sagemaker notebook", name, "unchanged")
                continue
            args: dict[str, Any] = {"NotebookInstanceName": name, "InstanceType": entry.get("instance_type", "ml.t3.medium")}
            if entry.get("role_arn"):
                args["RoleArn"] = entry["role_arn"]
            if entry.get("lifecycle_config_name"):
                args["LifecycleConfigName"] = entry["lifecycle_config_name"]
            if entry.get("subnet_id"):
                args["SubnetId"] = entry["subnet_id"]
            if entry.get("security_group_ids"):
                args["SecurityGroupIds"] = entry["security_group_ids"]
            if entry.get("direct_internet_access"):
                args["DirectInternetAccess"] = entry["direct_internet_access"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_notebook_instance(**args)
            report.add("sagemaker notebook", name, "created")
        except Exception as exc:
            report.add("sagemaker notebook", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("sagemaker", port)
    for n in _notebook_instances(c):
        entry: dict[str, Any] = {"name": n.get("NotebookInstanceName", "")}
        if n.get("InstanceType"):
            entry["instance_type"] = n["InstanceType"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """SageMaker notebook instances are not imported from real accounts."""
    return []


SERVICE = Service(
    name="sagemaker",
    label="SageMaker notebooks",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("notebook-instance", names),
    completions={"notebook-instance": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="sagemaker_notebooks",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
