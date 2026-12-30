"""``awsemu ecr-public``: ECR Public repositories (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import ecr_public as svc


@click.group()
def ecr_public():
    """ECR Public: repositories."""


@ecr_public.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List ECR Public repositories."""
    found = svc.names(client("ecr-public", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Repository"],
        [[n] for n in found],
        empty="No ECR Public repositories.",
    )
