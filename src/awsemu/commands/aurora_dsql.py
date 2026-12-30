"""``awsemu aurora-dsql``: Aurora DSQL clusters (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import aurora_dsql as svc


@click.group()
def aurora_dsql():
    """Aurora DSQL: clusters."""


@aurora_dsql.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Aurora DSQL clusters."""
    found = svc.names(client("dsql", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Cluster"],
        [[n] for n in found],
        empty="No Aurora DSQL clusters.",
    )
