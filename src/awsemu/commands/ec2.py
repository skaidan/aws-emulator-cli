"""``awsemu ec2``: EC2 networking (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import ec2 as svc


@click.group()
def ec2():
    """EC2: VPCs, subnets, security groups."""


@ec2.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List EC2 VPCs, subnets and security groups."""
    found = svc.names(client("ec2", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Resource ID"],
        [[n] for n in found],
        empty="No EC2 resources.",
    )
