"""``awsemu lightsail``: Lightsail instances (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import lightsail as svc


@click.group()
def lightsail():
    """Lightsail: instances."""


@lightsail.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Lightsail instances."""
    found = svc.names(client("lightsail", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Instance"],
        [[n] for n in found],
        empty="No Lightsail instances.",
    )
