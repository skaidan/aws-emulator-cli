"""``awsemu kinesisvideo``: Kinesis Video streams (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import kinesisvideo as svc


@click.group()
def kinesisvideo():
    """Kinesis Video: streams."""


@kinesisvideo.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Kinesis Video streams."""
    found = svc.names(client("kinesisvideo", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Stream"],
        [[n] for n in found],
        empty="No Kinesis Video streams.",
    )
