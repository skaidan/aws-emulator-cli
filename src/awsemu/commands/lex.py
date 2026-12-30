"""``awsemu lex``: Lex v2 bots (v0.16)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import lex as svc


@click.group()
def lex():
    """Lex v2: bots and conversations."""


@lex.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Lex v2 bots."""
    found = svc.names(client("lexv2-models", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Bot"],
        [[n] for n in found],
        empty="No Lex bots. Add some under 'lex:' in a seed.",
    )


@lex.command(name="say")
@click.argument("bot")
@click.argument("text")
@click.option("--locale", default="en_US", help="Locale (e.g. en_US).")
@click.option("--session", default="awsemu", help="Session id.")
@json_option
@pass_ctx
@handle_errors
def say(c: Ctx, bot: str, text: str, locale: str, session: str, as_json: bool):
    """Send text to a Lex bot and print the response.

    No real NLU runs locally; the emulator answers with a shaped response. Use
    it to test request shapes, error handling and retries, not real
    conversation understanding.
    """
    c = client("lexv2-runtime", c.port)
    resp = c.recognize_text(
        botId=bot,
        botAliasId="DSTHLAGL6A",  # the emulator's default test alias
        localeId=locale,
        sessionId=session,
        text=text,
    )
    resp = {k: v for k, v in resp.items() if k != "ResponseMetadata"}
    if as_json:
        ui.print_json(dump(resp))
        return
    messages = resp.get("messages", [])
    if messages:
        for m in messages:
            click.echo(m.get("content", ""))
    else:
        ui.print_json(dump(resp))
