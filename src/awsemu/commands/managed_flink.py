"""``awsemu managed-flink``: Managed Flink applications (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import managed_flink as svc


@click.group()
def managed_flink():
    """Managed Flink: applications."""


@managed_flink.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Managed Flink applications."""
    found = svc.names(client("kinesisanalyticsv2", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Application"],
        [[n] for n in found],
        empty="No Managed Flink applications.",
    )
