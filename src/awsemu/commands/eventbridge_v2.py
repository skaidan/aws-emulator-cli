"""``awsemu eventbridge-v2``: EventBridge V2 event buses (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import eventbridge_v2 as svc


@click.group()
def eventbridge_v2():
    """EventBridge V2: event buses."""


@eventbridge_v2.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List EventBridge V2 event buses."""
    found = svc.names(client("events", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Event Bus"],
        [[n] for n in found],
        empty="No EventBridge V2 event buses.",
    )
