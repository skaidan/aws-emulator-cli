"""``awsemu ses``: SES identities and the mail your code sent."""

from __future__ import annotations

import json

import click

from .. import proxy as px
from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import ses as svc


@click.group()
def ses():
    """SES: verified identities, and the mail sent through the proxy."""


@ses.command(name="identities")
@json_option
@pass_ctx
@handle_errors
def identities(c: Ctx, as_json: bool):
    """List identities (email addresses and domains) and their verification status.

    Locally an identity created through SES (not SES v2) is verified a few seconds later, with no email or DNS.
    """
    found = svc.identities(client("ses", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["identity", "type", "status"],
        [[i.identity, i.type, i.status] for i in found],
        empty="No SES identities. Add some under 'email_identities:' in a seed.",
    )


def _show(m: svc.SentOut, body: bool) -> None:
    click.echo(f"{m.time}  {m.sender} -> {', '.join([*m.to, *m.cc, *m.bcc])}  {m.subject}")  # no wrapping, for grep
    if body:
        click.echo("    " + m.body.rstrip().replace("\n", "\n    "))


@ses.command(name="sent")
@click.option("--to", "to", metavar="ADDR", help="Only mail to this address (To, Cc or Bcc).")
@click.option("--follow", "-f", is_flag=True, help="Keep showing new mail as it's sent (Ctrl-C to stop).")
@click.option("--body", "show_body", is_flag=True, help="Also print each message's body.")
@json_option
@pass_ctx
@handle_errors
def sent(c: Ctx, to: str | None, follow: bool, show_body: bool, as_json: bool):
    """The mail your code sent (SendEmail and SendRawEmail, SES and SES v2).

    The emulator doesn't keep sent mail, so this reads the proxy's calls log: it only shows mail sent through
    'awsemu proxy start -d --bodies' (or 'awsemu exec --proxy', or the pytest plugin's proxy) with bodies logged.
    With --json: a list; with --follow --json, one JSON object per line.
    """
    if follow:
        px.need_running(c.port)
    path = px.ProxyFiles(c.port).calls

    def emit(m: svc.SentOut) -> None:
        if as_json and follow:
            click.echo(json.dumps(dump(m)))  # one object per line, for jq
        elif not as_json:
            _show(m, show_body)

    found = svc.sent(px.read_calls(path), to)
    if as_json and not follow:
        ui.print_json(dump(found))
        return
    for m in found:
        emit(m)
    if not follow:
        if not found:
            ui.echo("No mail logged. Start the proxy with --bodies and send your code through it.", "muted")
        return
    try:
        for call in px.tail_calls(path):
            for m in svc.sent([call], to):
                emit(m)
    except KeyboardInterrupt:
        pass
