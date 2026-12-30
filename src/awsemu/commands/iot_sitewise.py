"""``awsemu iot-sitewise``: IoT SiteWise assets (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import iot_sitewise as svc


@click.group()
def iot_sitewise():
    """IoT SiteWise: assets."""


@iot_sitewise.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List IoT SiteWise assets."""
    found = svc.names(client("iotsitewise", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Asset"],
        [[n] for n in found],
        empty="No IoT SiteWise assets.",
    )
