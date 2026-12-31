"""AWS Batch (v0.17).

Compute environments, job queues and job definitions. Check first whether builds
and pipeline runs actually execute.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _job_queues(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_job_queues", "jobQueues")


def names(c: Any) -> list[str]:
    """Batch job queues by name."""
    return sorted(q.get("jobQueueName", "") for q in _job_queues(c))


def details(port: int, name: str) -> Any:
    """The job queue by name."""
    c = clients.client("batch", port)
    for q in _job_queues(c):
        if q.get("jobQueueName") == name:
            return q
    raise RuntimeErrorWithHint(f"no Batch job queue '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:batch:REGION:ACCOUNT:job-queue/NAME``."""
    if a.kind == "job-queue" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Batch resource in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Batch job queues by name: created once, never changed or deleted."""
    c = clients.client("batch", port)
    for entry in seed.section("batch_job_queues"):
        name = entry["name"]
        try:
            existing = next((q for q in _job_queues(c) if q.get("jobQueueName") == name), None)
            if existing:
                report.add("batch job queue", name, "unchanged")
                continue
            args: dict[str, Any] = {"jobQueueName": name}
            if entry.get("priority") is not None:
                args["priority"] = entry["priority"]
            if entry.get("compute_environment_order"):
                args["computeEnvironmentOrder"] = entry["compute_environment_order"]
            if entry.get("state"):
                args["state"] = entry["state"]
            c.create_job_queue(**args)
            report.add("batch job queue", name, "created")
        except Exception as exc:
            report.add("batch job queue", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``batch_job_queues`` from the emulator."""
    out: list[dict[str, Any]] = []
    for q in _job_queues(c):
        entry: dict[str, Any] = {"name": q.get("jobQueueName", "")}
        if q.get("jobQueueArn"):
            entry["arn"] = q["jobQueueArn"]
        if q.get("priority") is not None:
            entry["priority"] = q["priority"]
        if q.get("status"):
            entry["status"] = q["status"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("batch", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Batch job queues are not imported from real accounts."""
    return []


SERVICE = Service(
    name="batch",
    label="Batch job queues",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("job-queue", names),
    completions={"job-queue": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="batch_job_queues",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
