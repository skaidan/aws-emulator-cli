"""``awsemu opensearch``: OpenSearch domains and collections (v0.16)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import opensearch as svc


@click.group()
def opensearch():
    """OpenSearch: domains and collections."""


@opensearch.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List OpenSearch domains and OpenSearch Serverless collections.

    Only the control plane is listed. The roadmap asks to first find out whether
    the emulator serves the search data plane (index, search) before adding
    ``awsemu search query``.
    """
    found = svc.names(client("opensearch", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Domain / Collection"],
        [[n] for n in found],
        empty="No OpenSearch domains or collections. Add some under 'opensearch:' in a seed.",
    )
