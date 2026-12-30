"""``awsemu route53-resolver``: Route 53 Resolver endpoints (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import route53resolver as svc


@click.group()
def route53resolver():
    """Route 53 Resolver: endpoints and rules."""


@route53resolver.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Route 53 Resolver endpoints."""
    found = svc.names(client("route53resolver", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Resolver Endpoint"],
        [[n] for n in found],
        empty="No Route 53 Resolver endpoints.",
    )
