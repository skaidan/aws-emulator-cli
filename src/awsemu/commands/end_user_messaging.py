"""``awsemu end-user-messaging``: End User Messaging origination numbers (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import end_user_messaging as svc


@click.group()
def end_user_messaging():
    """End User Messaging: origination numbers."""


@end_user_messaging.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List End User Messaging origination numbers."""
    found = svc.names(client("sms-voice", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Origination Number"],
        [[n] for n in found],
        empty="No End User Messaging origination numbers.",
    )
