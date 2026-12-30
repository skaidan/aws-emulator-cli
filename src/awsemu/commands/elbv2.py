"""``awsemu elbv2``: Elastic Load Balancing v2 (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import elbv2 as svc


@click.group()
def elbv2():
    """ELBv2: load balancers and target groups."""


@elbv2.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List ELBv2 load balancers and target groups."""
    found = svc.names(client("elasticloadbalancingv2", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Resource Name"],
        [[n] for n in found],
        empty="No ELBv2 resources.",
    )
