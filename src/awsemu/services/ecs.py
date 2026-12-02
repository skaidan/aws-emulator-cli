"""Amazon ECS: clusters with their services and tasks (read-only: they belong in infrastructure code)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

DESCRIBE_SERVICES_MAX = 10  # services DescribeServices takes at once
DESCRIBE_TASKS_MAX = 100


@dataclass
class ServiceOut:
    """One service in ``awsemu ecs ls --json``."""

    name: str
    status: str
    desired: int
    running: int
    pending: int
    task_definition: str  # "family:revision"


@dataclass
class TaskOut:
    """One task of a cluster (listed only with ``--cluster``)."""

    task: str  # the task's id
    task_definition: str
    status: str  # the last status: PROVISIONING, PENDING, RUNNING, STOPPED...
    desired_status: str
    group: str  # "service:NAME" or "family:NAME"


@dataclass
class ClusterOut:
    """One cluster in ``awsemu ecs ls --json``; ``tasks`` is filled only when one cluster was asked for."""

    name: str
    status: str
    running_tasks: int
    pending_tasks: int
    services: list[ServiceOut]
    tasks: list[TaskOut]


def _last(arn: str) -> str:
    return arn.rsplit("/", 1)[-1]


def names(c: Any) -> list[str]:
    return [_last(a) for a in pages(c, "list_clusters", "clusterArns")]


def _chunks(items: list[Any], size: int) -> list[list[Any]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _services(c: Any, cluster: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for batch in _chunks(pages(c, "list_services", "serviceArns", cluster=cluster), DESCRIBE_SERVICES_MAX):
        out += c.describe_services(cluster=cluster, services=batch).get("services", [])
    return out


def _tasks(c: Any, cluster: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for batch in _chunks(pages(c, "list_tasks", "taskArns", cluster=cluster), DESCRIBE_TASKS_MAX):
        out += c.describe_tasks(cluster=cluster, tasks=batch).get("tasks", [])
    return out


def _cluster(c: Any, cluster: dict[str, Any], with_tasks: bool) -> ClusterOut:
    name = cluster["clusterName"]
    services = [
        ServiceOut(
            s["serviceName"],
            s.get("status", ""),
            s.get("desiredCount", 0),
            s.get("runningCount", 0),
            s.get("pendingCount", 0),
            _last(s.get("taskDefinition", "")),
        )
        for s in _services(c, name)
    ]
    tasks = (
        [
            TaskOut(
                _last(t["taskArn"]),
                _last(t.get("taskDefinitionArn", "")),
                t.get("lastStatus", ""),
                t.get("desiredStatus", ""),
                t.get("group", ""),
            )
            for t in _tasks(c, name)
        ]
        if with_tasks
        else []
    )
    return ClusterOut(
        name,
        cluster.get("status", ""),
        cluster.get("runningTasksCount", 0),
        cluster.get("pendingTasksCount", 0),
        services,
        tasks,
    )


def clusters(c: Any, only: str | None = None) -> list[ClusterOut]:
    """Every cluster with its services; with ``only`` (a name or an ARN) just that one, with its tasks too."""
    wanted = [only] if only else pages(c, "list_clusters", "clusterArns")
    found: list[dict[str, Any]] = []
    for batch in _chunks(wanted, DESCRIBE_TASKS_MAX):
        found += c.describe_clusters(clusters=batch).get("clusters", [])
    if only and not found:
        raise RuntimeErrorWithHint(f"no ECS cluster '{only}'", "List them with 'awsemu ecs ls'.")
    return [_cluster(c, x, bool(only)) for x in found]


def details(port: int, name: str) -> Any:
    """The cluster with its services and tasks."""
    c = clients.client("ecs", port)
    found = c.describe_clusters(clusters=[name]).get("clusters", [])
    if not found:
        raise RuntimeErrorWithHint(f"no ECS cluster '{name}'", "List them with 'awsemu ecs ls'.")
    return {"Cluster": found[0], "Services": _services(c, name), "Tasks": _tasks(c, name)}


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:ecs:REGION:ACCOUNT:cluster/NAME``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no cluster in {full}", "Use arn:aws:ecs:REGION:ACCOUNT:cluster/NAME.")


SERVICE = Service(
    name="ecs",
    label="ECS clusters",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "apply": "services and task definitions belong in infrastructure code; awsemu only lists them",
        "export": "services and task definitions belong in infrastructure code; awsemu only lists them",
        "seed_import": "services and task definitions belong in infrastructure code; awsemu only lists them",
        "cost": "ECS is billed by the vCPU and memory a task uses, which the proxy's log of API calls doesn't show",
    },
)
