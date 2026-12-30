"""``awsemu autoscaling``: Auto Scaling groups (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import autoscaling as svc


@click.group()
def autoscaling():
    """Auto Scaling: groups and policies."""


@autoscaling.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Auto Scaling groups."""
    found = svc.names(client("autoscaling", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Auto Scaling Group"],
        [[n] for n in found],
        empty="No Auto Scaling groups.",
    )
