"""``awsemu synthetics``: CloudWatch Synthetics canaries (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import synthetics as svc


@click.group()
def synthetics():
    """CloudWatch Synthetics: canaries."""


@synthetics.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Synthetics canaries."""
    found = svc.names(client("synthetics", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Canary"],
        [[n] for n in found],
        empty="No Synthetics canaries.",
    )
