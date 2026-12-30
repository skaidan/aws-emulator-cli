"""``awsemu bedrock-data-automation``: Bedrock Data Automation projects (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import bedrock_data_automation as svc


@click.group()
def bedrock_data_automation():
    """Bedrock Data Automation: projects."""


@bedrock_data_automation.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Bedrock Data Automation projects."""
    found = svc.names(client("bedrock-agentcore", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Project"],
        [[n] for n in found],
        empty="No Bedrock Data Automation projects.",
    )
