"""``awsemu greengrass-v2``: Greengrass v2 core devices (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import greengrass_v2 as svc


@click.group()
def greengrass_v2():
    """Greengrass v2: core devices."""


@greengrass_v2.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Greengrass v2 core devices."""
    found = svc.names(client("greengrassv2", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Core Device"],
        [[n] for n in found],
        empty="No Greengrass v2 core devices.",
    )
