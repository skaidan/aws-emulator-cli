"""``awsemu identity-center``: IAM Identity Center instances (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import sso_admin as svc


@click.group()
def identity_center():
    """IAM Identity Center: instances."""


@identity_center.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List IAM Identity Center instances."""
    found = svc.names(client("sso-admin", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Instance ARN"],
        [[n] for n in found],
        empty="No IAM Identity Center instances.",
    )
