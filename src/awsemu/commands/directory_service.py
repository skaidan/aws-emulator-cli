"""``awsemu directory-service``: Directory Service directories (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import ds as svc


@click.group()
def directory_service():
    """Directory Service: directories."""


@directory_service.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Directory Service directories."""
    found = svc.names(client("ds", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Directory"],
        [[n] for n in found],
        empty="No Directory Service directories.",
    )
