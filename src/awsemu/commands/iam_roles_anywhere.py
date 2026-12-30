"""``awsemu iam-roles-anywhere``: IAM Roles Anywhere trust profiles (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import roles_anywhere as svc


@click.group()
def iam_roles_anywhere():
    """IAM Roles Anywhere: trust profiles."""


@iam_roles_anywhere.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List IAM Roles Anywhere trust profiles."""
    found = svc.names(client("rolesanywhere", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Trust Profile"],
        [[n] for n in found],
        empty="No IAM Roles Anywhere trust profiles.",
    )
