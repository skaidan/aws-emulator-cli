"""``awsemu msk``: MSK clusters and MSK Connect connectors (v0.16)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import msk as svc


@click.group()
def msk():
    """MSK: Kafka clusters and MSK Connect connectors."""


@msk.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List MSK clusters and MSK Connect connectors.

    Only the control plane is listed. The roadmap asks to first find out whether
    brokers really run (bootstrap brokers you can connect to) before adding
    ``awsemu kafka produce/consume``.
    """
    found = svc.names(client("kafka", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Cluster / Connector"],
        [[n] for n in found],
        empty="No MSK clusters or connectors. Add some under 'kafka:' in a seed.",
    )
