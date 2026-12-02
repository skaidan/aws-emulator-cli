"""``awsemu firehose``: delivery streams and records."""

from __future__ import annotations

import sys

import click

from .. import exitcodes, ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import firehose as svc


@click.group()
def firehose():
    """Firehose: delivery streams to S3, and putting records in them."""


@firehose.command(name="ls")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List delivery streams with their status, source and destination."""
    found = svc.streams(client("firehose", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["stream", "status", "source", "destination"],
        [[s.name, s.status, s.source.split(":", 5)[-1] or "direct", s.destination] for s in found],
        empty="No delivery streams. Add some under 'delivery_streams:' in a seed.",
    )


@firehose.command(name="put")
@click.argument("stream", shell_complete=complete("delivery-stream"))
@click.argument("data", required=False)
@click.option("--file", "file_", type=click.File("rb"), help="One record per line of a file ('-' = stdin).")
@json_option
@pass_ctx
@handle_errors
def put(c: Ctx, stream: str, data: str | None, file_, as_json: bool):
    """Put one record, or a record per line of a file: 'awsemu firehose put clicks '{"page": "/"}''.

    Each line of --file ends with a newline (Firehose doesn't add one), so S3 objects keep one record per line.
    Exits 1 if any record failed.
    """
    if (data is None) == (file_ is None):
        raise click.UsageError("give DATA or --file, not both" if data is not None else "give DATA or --file")
    if data is not None:
        records = [data.encode("utf-8")]
    else:
        lines = [x for x in file_.read().splitlines(keepends=True) if x.strip()]
        records = [x if x.endswith(b"\n") else x + b"\n" for x in lines]
    if not records:
        raise click.UsageError("the file has no records (empty lines don't count)")
    result = svc.put(client("firehose", c.port), stream, records)
    if as_json:
        ui.print_json(dump(result))
    elif result.failed:
        ui.error(f"{result.failed} of {len(records)} record(s) failed", "; ".join(result.errors))
    else:
        ui.success(f"put {result.sent} record(s) in {stream}")
    if result.failed:
        sys.exit(exitcodes.FAILED)
