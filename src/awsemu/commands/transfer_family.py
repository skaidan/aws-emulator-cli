"""``awsemu transfer-family``: Transfer Family servers (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import transfer as svc


@click.group()
def transfer_family():
    """Transfer Family: SFTP servers."""


@transfer_family.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Transfer Family servers."""
    found = svc.names(client("transfer", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Server"],
        [[n] for n in found],
        empty="No Transfer Family servers.",
    )
