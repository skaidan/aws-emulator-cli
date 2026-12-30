"""``awsemu ddb-streams``: DynamoDB Streams (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, pass_ctx
from ..services import dynamodbstreams as svc


@click.group()
def ddb_streams():
    """DynamoDB Streams: change records."""


@ddb_streams.command(name="ls")
@pass_ctx
@handle_errors
def ls(c: Ctx):
    """DynamoDB Streams has no listable control-plane resources."""
    click.echo("DynamoDB Streams has no listable control-plane resources.")
