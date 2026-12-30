"""``awsemu dax``: DAX clusters (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import dax as svc


@click.group()
def dax():
    """DAX: clusters."""


@dax.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List DAX clusters."""
    found = svc.names(client("dax", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Cluster"],
        [[n] for n in found],
        empty="No DAX clusters.",
    )
