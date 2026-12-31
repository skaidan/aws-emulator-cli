"""Amazon EMR (v0.17).

Clusters. EMR Serverless job runs are recorded but not executed.
Score: EMR 90.2%, EMR Serverless 90.6%.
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


def _clusters(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_clusters", "Clusters")


def names(c: Any) -> list[str]:
    """EMR clusters by id."""
    return sorted(cl.get("Id", "") for cl in _clusters(c))


def details(port: int, name: str) -> Any:
    """The cluster by id."""
    c = clients.client("emr", port)
    for cl in _clusters(c):
        if cl.get("Id") == name:
            return cl
    raise RuntimeErrorWithHint(f"no EMR cluster '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:elasticmapreduce:REGION:ACCOUNT:cluster/ID``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no EMR cluster in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """EMR clusters: created once, never changed or deleted."""
    c = clients.client("emr", port)
    for entry in seed.section("emr_clusters"):
        name = entry["name"]
        try:
            existing = next((cl for cl in _clusters(c) if cl.get("Name") == name), None)
            if existing:
                report.add("emr cluster", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name, "ReleaseLabel": entry.get("release_label", "emr-6.15.0")}
            if entry.get("applications"):
                args["Applications"] = [{"Name": app} for app in entry["applications"]]
            if entry.get("service_role"):
                args["ServiceRole"] = entry["service_role"]
            if entry.get("instance_groups"):
                args["Instances"] = {"InstanceGroups": entry["instance_groups"]}
            if entry.get("configurations"):
                args["Configurations"] = entry["configurations"]
            if entry.get("bootstrap_actions"):
                args["BootstrapActions"] = entry["bootstrap_actions"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.run_job_flow(**args)
            report.add("emr cluster", name, "created")
        except Exception as exc:
            report.add("emr cluster", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("emr", port)
    for cl in _clusters(c):
        entry: dict[str, Any] = {"name": cl.get("Name", "")}
        if cl.get("ReleaseLabel"):
            entry["release_label"] = cl["ReleaseLabel"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """EMR clusters are not imported from real accounts."""
    return []


SERVICE = Service(
    name="emr",
    arn="elasticmapreduce",
    label="EMR clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="emr_clusters",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
