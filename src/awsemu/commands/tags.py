"""``awsemu tags``: Resource Groups Tagging API (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import resourcegroupstaggingapi as svc


@click.group()
def tags():
    """Resource Groups Tagging API: tags across all services."""


@tags.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List all tagged resources across services."""
    found = svc.names(client("resourcegroupstaggingapi", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Resource ARN"],
        [[n] for n in found],
        empty="No tagged resources.",
    )


@tags.command(name="get")
@click.argument("resource_arn")
@json_option
@pass_ctx
@handle_errors
def get(c: Ctx, resource_arn: str, as_json: bool):
    """Get tags for a resource ARN."""
    found = svc.details(c.port, resource_arn)
    if as_json:
        ui.print_json(dump(found))
        return
    mappings = found.get("ResourceTagMappingList", [])
    if not mappings:
        click.echo("No tags found.")
        return
    tags = mappings[0].get("Tags", [])
    ui.table(["Key", "Value"], [[t.get("Key", ""), t.get("Value", "")] for t in tags])
