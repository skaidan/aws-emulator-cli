"""``awsemu ecs``: clusters, services and tasks."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import ecs as svc


@click.group()
def ecs():
    """ECS: clusters with their services and tasks (create them with your infrastructure code)."""


@ecs.command(name="ls")
@click.option("--cluster", shell_complete=complete("cluster"), help="Only this cluster (name or ARN), with its tasks.")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, cluster: str | None, as_json: bool):
    """List clusters with their services (desired and running tasks, task definition).

    With --cluster, also that cluster's tasks. The emulator accepts tasks but doesn't run them:
    they stay PENDING.
    """
    found = svc.clusters(client("ecs", c.port), cluster)
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["cluster", "status", "running", "pending", "services"],
        [[x.name, x.status, x.running_tasks, x.pending_tasks, len(x.services)] for x in found],
        empty="No clusters. Create them with your infrastructure code.",
    )
    for x in found:
        if x.services or cluster:
            ui.table(
                ["service", "status", "desired", "running", "pending", "task definition"],
                [[s.name, s.status, s.desired, s.running, s.pending, s.task_definition] for s in x.services],
                title=f"{x.name}: services",
                empty="No services.",
            )
        if cluster:
            ui.table(
                ["task", "status", "desired", "group", "task definition"],
                [[t.task, t.status, t.desired_status, t.group, t.task_definition] for t in x.tasks],
                title=f"{x.name}: tasks",
                empty="No tasks.",
            )
