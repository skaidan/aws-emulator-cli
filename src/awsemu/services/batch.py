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
    raise RuntimeErrorWithHint(f"no Batch job queue '{name}'", "List them with 'awsemu batch ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:batch:REGION:ACCOUNT:job-queue/NAME``."""
    if a.kind == "job-queue" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Batch resource in {full}")


SERVICE = Service(
    name="batch",
    label="Batch job queues",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("jobQueue", names),
    completions={"jobQueue": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
