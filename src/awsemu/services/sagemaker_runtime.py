"""Amazon SageMaker runtime (v0.18).

Endpoints. Score 90.4%.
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


def _endpoints(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_endpoints", "Endpoints")


def names(c: Any) -> list[str]:
    """SageMaker endpoints by name."""
    return sorted(e.get("EndpointName", "") for e in _endpoints(c))


def details(port: int, name: str) -> Any:
    """The endpoint by name."""
    c = clients.client("sagemaker", port)
    for e in _endpoints(c):
        if e.get("EndpointName") == name:
            return e
    raise RuntimeErrorWithHint(f"no SageMaker endpoint '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:sagemaker:REGION:ACCOUNT:endpoint/NAME``."""
    if a.kind == "endpoint" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no SageMaker endpoint in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """SageMaker endpoints by name: created once, never changed or deleted."""
    c = clients.client("sagemaker", port)
    for entry in seed.section("sagemaker_runtime_endpoints"):
        name = entry["name"]
        try:
            existing = next((e for e in _endpoints(c) if e.get("EndpointName") == name), None)
            if existing:
                report.add("sagemaker endpoint", name, "unchanged")
                continue
            args: dict[str, Any] = {"EndpointName": name}
            if entry.get("endpoint_config_name"):
                args["EndpointConfigName"] = entry["endpoint_config_name"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_endpoint(**args)
            report.add("sagemaker endpoint", name, "created")
        except Exception as exc:
            report.add("sagemaker endpoint", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``sagemaker_runtime_endpoints`` from the emulator."""
    out: list[dict[str, Any]] = []
    for e in _endpoints(c):
        entry: dict[str, Any] = {"name": e.get("EndpointName", "")}
        if e.get("EndpointConfigName"):
            entry["endpoint_config_name"] = e["EndpointConfigName"]
        if e.get("EndpointStatus"):
            entry["endpoint_status"] = e["EndpointStatus"]
        if e.get("CreationTime"):
            entry["creation_time"] = str(e["CreationTime"])
        if e.get("LastModifiedTime"):
            entry["last_modified_time"] = str(e["LastModifiedTime"])
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("sagemaker", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """SageMaker endpoints are not imported from real accounts."""
    return []


SERVICE = Service(
    name="sagemaker-runtime",
    alias="sagemaker-runtime",
    arn="sagemaker",
    label="SageMaker runtime endpoints",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("endpoint", names),
    completions={"endpoint": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="sagemaker_runtime_endpoints",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
