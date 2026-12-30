"""``awsemu application-auto-scaling``: Application Auto Scaling targets (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import application_autoscaling as svc


@click.group()
def application_auto_scaling():
    """Application Auto Scaling: scalable targets."""


@application_auto_scaling.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Application Auto Scaling scalable targets."""
    found = svc.names(client("application-autoscaling", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Scalable Target"],
        [[n] for n in found],
        empty="No Application Auto Scaling scalable targets.",
    )
