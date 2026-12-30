"""``awsemu cloudtrail``: CloudTrail trails and management events (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import cloudtrail as svc


@click.group()
def cloudtrail():
    """CloudTrail: trails and management events."""


@cloudtrail.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List CloudTrail trails."""
    found = svc.names(client("cloudtrail", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Trail"],
        [[n] for n in found],
        empty="No CloudTrail trails.",
    )


@cloudtrail.command(name="trail")
@click.argument("name", shell_complete=complete("cloudtrail-trail"))
@click.option("--follow", is_flag=True, help="Follow new management events on the trail.")
@pass_ctx
@handle_errors
def trail(c: Ctx, name: str, follow: bool):
    """Show a CloudTrail trail and its management events.

    Next to the proxy's calls log, this shows what the emulator recorded.
    """
    found = svc.details(c.port, name)
    if not follow:
        ui.print_json(dump(found))
        return
    raise NotImplementedError(
        "awsemu cloudtrail trail --follow needs the emulator to stream events; see v0.17."
    )
