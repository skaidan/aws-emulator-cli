"""``awsemu polly``: Polly voices (v0.16)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import polly as svc


@click.group()
def polly():
    """Polly: text-to-speech voices."""


@polly.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Polly voices."""
    found = svc.names(client("polly", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Voice"],
        [[n] for n in found],
        empty="No Polly voices.",
    )
