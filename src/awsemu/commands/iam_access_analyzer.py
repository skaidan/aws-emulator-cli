"""``awsemu iam-access-analyzer``: IAM Access Analyzer analyzers (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import accessanalyzer as svc


@click.group()
def iam_access_analyzer():
    """IAM Access Analyzer: analyzers."""


@iam_access_analyzer.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List IAM Access Analyzer analyzers."""
    found = svc.names(client("accessanalyzer", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Analyzer"],
        [[n] for n in found],
        empty="No IAM Access Analyzer analyzers.",
    )
