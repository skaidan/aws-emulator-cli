"""``awsemu price-list-api``: AWS Price List API (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, pass_ctx
from ..services import pricing as svc


@click.group()
def price_list_api():
    """Price List API: pricing data."""


@price_list_api.command(name="ls")
@pass_ctx
@handle_errors
def ls(c: Ctx):
    """Price List API has no listable control-plane resources."""
    click.echo("Price List API has no listable control-plane resources.")
