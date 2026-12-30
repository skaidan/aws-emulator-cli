"""``awsemu location-service``: Location Service place indexes (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import location as svc


@click.group()
def location_service():
    """Location Service: place indexes."""


@location_service.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Location Service place indexes."""
    found = svc.names(client("geo", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Place Index"],
        [[n] for n in found],
        empty="No Location Service place indexes.",
    )
