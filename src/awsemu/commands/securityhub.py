"""``awsemu securityhub``: Security Hub (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, pass_ctx
from ..services import securityhub as svc


@click.group()
def securityhub():
    """Security Hub."""


@securityhub.command(name="ls")
@pass_ctx
@handle_errors
def ls(c: Ctx):
    """Security Hub has no listable control-plane resources."""
    click.echo("Security Hub has no listable control-plane resources.")
