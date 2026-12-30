"""``awsemu codeartifact``: CodeArtifact domains (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import codeartifact as svc


@click.group()
def codeartifact():
    """CodeArtifact: domains and repositories."""


@codeartifact.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List CodeArtifact domains."""
    found = svc.names(client("codeartifact", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Domain"],
        [[n] for n in found],
        empty="No CodeArtifact domains.",
    )
