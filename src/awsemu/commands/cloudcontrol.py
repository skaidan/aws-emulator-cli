"""``awsemu cloudcontrol``: Cloud Control API resources (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import cloudcontrol as svc


@click.group()
def cloudcontrol():
    """Cloud Control API: generic resource listing."""


@cloudcontrol.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Cloud Control API resources (S3 buckets, SQS queues, DynamoDB tables)."""
    found = svc.names(client("cloudcontrol", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Resource identifier"],
        [[n] for n in found],
        empty="No Cloud Control resources.",
    )
