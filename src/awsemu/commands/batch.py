"""``awsemu batch``: Batch job queues (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import batch as svc


@click.group()
def batch():
    """Batch: job queues and compute environments."""


@batch.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Batch job queues."""
    found = svc.names(client("batch", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Job Queue"],
        [[n] for n in found],
        empty="No Batch job queues.",
    )
