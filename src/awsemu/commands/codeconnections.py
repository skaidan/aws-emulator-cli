"""``awsemu code-connections``: CodeConnections connections (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import codeconnections as svc


@click.group()
def code_connections():
    """CodeConnections: connections."""


@code_connections.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List CodeConnections connections."""
    found = svc.names(client("codeconnections", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Connection"],
        [[n] for n in found],
        empty="No CodeConnections connections.",
    )
