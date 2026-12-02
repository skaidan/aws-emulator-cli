"""``awsemu glue``: the Data Catalog's databases and tables."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import glue as svc


@click.group()
def glue():
    """Glue: databases and tables of the Data Catalog (the ones Athena queries)."""


@glue.command(name="ls")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List tables with their database, format, S3 location and number of columns."""
    found = svc.tables(client("glue", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["database", "table", "format", "location", "columns"],
        [[t.database, t.table, t.format or "other", t.location, t.columns] for t in found],
        empty="No tables. Add some under 'glue_databases:' in a seed.",
    )
