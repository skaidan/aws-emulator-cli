"""``awsemu bedrock-agentcore``: Bedrock AgentCore agent runtimes (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import bedrock_agentcore as svc


@click.group()
def bedrock_agentcore():
    """Bedrock AgentCore: agent runtimes."""


@bedrock_agentcore.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Bedrock AgentCore agent runtimes."""
    found = svc.names(client("bedrock-agentcore", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Agent Runtime"],
        [[n] for n in found],
        empty="No Bedrock AgentCore agent runtimes.",
    )
