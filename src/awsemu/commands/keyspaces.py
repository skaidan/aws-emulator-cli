"""``awsemu keyspaces``: Keyspaces keyspaces (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import keyspaces as svc


@click.group()
def keyspaces():
    """Keyspaces: keyspaces."""


@keyspaces.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Keyspaces keyspaces."""
    found = svc.names(client("keyspaces", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Keyspace"],
        [[n] for n in found],
        empty="No Keyspaces keyspaces.",
    )
