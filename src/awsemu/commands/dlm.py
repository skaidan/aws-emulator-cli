"""``awsemu dlm``: DLM lifecycle policies (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import dlm as svc


@click.group()
def dlm():
    """DLM: lifecycle policies."""


@dlm.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List DLM lifecycle policies."""
    found = svc.names(client("dlm", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Policy"],
        [[n] for n in found],
        empty="No DLM lifecycle policies.",
    )
