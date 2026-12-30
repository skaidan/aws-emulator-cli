"""``awsemu image-builder``: Image Builder pipelines (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import imagebuilder as svc


@click.group()
def image_builder():
    """Image Builder: image pipelines."""


@image_builder.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Image Builder image pipelines."""
    found = svc.names(client("imagebuilder", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Pipeline"],
        [[n] for n in found],
        empty="No Image Builder pipelines.",
    )
