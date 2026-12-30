"""``awsemu codecommit``: CodeCommit repositories (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import codecommit as svc


@click.group()
def codecommit():
    """CodeCommit: repositories."""


@codecommit.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List CodeCommit repositories."""
    found = svc.names(client("codecommit", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Repository"],
        [[n] for n in found],
        empty="No CodeCommit repositories.",
    )
