"""``awsemu serverless-application-repository``: Serverless Application Repository applications (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import serverless_app_repo as svc


@click.group()
def serverless_application_repository():
    """Serverless Application Repository: applications."""


@serverless_application_repository.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Serverless Application Repository applications."""
    found = svc.names(client("serverlessrepo", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Application"],
        [[n] for n in found],
        empty="No Serverless Application Repository applications.",
    )
