"""``awsemu network-firewall``: Network Firewall firewalls (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import network_firewall as svc


@click.group()
def network_firewall():
    """Network Firewall: firewalls."""


@network_firewall.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Network Firewall firewalls."""
    found = svc.names(client("network-firewall", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Firewall"],
        [[n] for n in found],
        empty="No Network Firewall firewalls.",
    )
