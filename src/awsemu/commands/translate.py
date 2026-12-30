"""``awsemu translate``: Translate custom terminologies (v0.16)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import translate as svc


@click.group()
def translate():
    """Translate: text translation and custom terminologies."""


@translate.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Translate custom terminologies."""
    found = svc.names(client("translate", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Terminology"],
        [[n] for n in found],
        empty="No Translate terminologies.",
    )
