"""``awsemu cwlogs``: CloudWatch Logs, log groups and their events."""

from __future__ import annotations

import time
from datetime import datetime

import click

from .. import errors, ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import logs as logs_service
from ..services import pages
from ..services.logs import LogGroupOut, LogLine
from ._common import client_error, follow_log_events, is_error


@click.group()
def cwlogs():
    """CloudWatch Logs: log groups and their events."""


@cwlogs.command(name="ls")
@click.option("--prefix", default="", help="Only log groups whose name starts with this.")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, prefix: str, as_json: bool):
    """List log groups."""
    found = pages(
        client("logs", c.port),
        "describe_log_groups",
        "logGroups",
        **({"logGroupNamePrefix": prefix} if prefix else {}),  # type: ignore[arg-type]
    )
    groups = [
        LogGroupOut(
            logGroupName=g["logGroupName"],
            storedBytes=g.get("storedBytes", 0),
            creationTime=g.get("creationTime"),
            retentionInDays=g.get("retentionInDays"),
        )
        for g in found
    ]
    if as_json:
        ui.print_json(dump(groups))
        return
    rows = [
        [
            g.logGroupName,
            ui.human_size(g.storedBytes),
            f"{g.retentionInDays} days" if g.retentionInDays else "never expires",
            datetime.fromtimestamp(g.creationTime / 1000).strftime("%Y-%m-%d %H:%M:%S") if g.creationTime else "",
        ]
        for g in groups
    ]
    ui.table(["log group", "stored", "retention", "created"], rows, empty="No log groups.")


@cwlogs.command(name="tail")
@click.argument("group", shell_complete=complete("log-group"))
@click.option(
    "--since", type=int, default=10, show_default=True, metavar="MINUTES", help="Start this many minutes ago."
)
@click.option("--filter", "pattern", metavar="PATTERN", help="CloudWatch filter pattern (e.g. ERROR).")
@click.option("-f", "--follow", is_flag=True, help="Keep printing new events (waits for the group if it's missing).")
@json_option
@pass_ctx
@handle_errors
def tail(c: Ctx, group: str, since: int, pattern: str | None, follow: bool, as_json: bool):
    """Print the events of a log group."""
    logs = client("logs", c.port)
    start = int((time.time() - since * 60) * 1000)

    def show(ev: dict) -> None:
        if as_json:
            line = LogLine(ev["timestamp"], ev.get("logStreamName", ""), ev["message"], ev["eventId"])
            click.echo(ui.to_json(dump(line), indent=None))
            return
        ts = time.strftime("%H:%M:%S", time.localtime(ev["timestamp"] / 1000))
        ui.echo(f"{ts}  {ev.get('logStreamName', '')}  {ev['message'].rstrip()}")

    def waiting() -> None:
        ui.echo(f"No log group {group} yet; waiting for it (Ctrl+C to stop).", "muted", err=True)

    try:
        if follow:
            for ev in follow_log_events(logs, group, start, pattern, on_missing=waiting):
                show(ev)
            return
        for ev in logs_service.events(logs, group, start, pattern):
            show(ev)
    except client_error() as exc:
        if not is_error(exc, "ResourceNotFound"):
            raise
        raise errors.AwsemuError(f"no log group {group}", "List them with 'awsemu cwlogs ls'.") from exc
    except KeyboardInterrupt:
        pass
