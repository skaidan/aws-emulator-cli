"""``awsemu lambda-microvms``: Lambda MicroVMs (v0.18)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, pass_ctx
from ..services import lambda_microvms as svc


@click.group()
def lambda_microvms():
    """Lambda MicroVMs."""


@lambda_microvms.command(name="ls")
@pass_ctx
@handle_errors
def ls(c: Ctx):
    """Lambda MicroVMs has no listable control-plane resources."""
    click.echo("Lambda MicroVMs has no listable control-plane resources.")
