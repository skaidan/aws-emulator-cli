"""``awsemu documentdb-elastic``: DocumentDB Elastic clusters (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import documentdb_elastic as svc


@click.group()
def documentdb_elastic():
    """DocumentDB Elastic: clusters."""


@documentdb_elastic.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List DocumentDB Elastic clusters."""
    found = svc.names(client("docdb-elastic", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Cluster"],
        [[n] for n in found],
        empty="No DocumentDB Elastic clusters.",
    )
