"""``awsemu athena``: run SQL over the tables of the Glue catalog."""

from __future__ import annotations

import csv
import sys

import click

from .. import ui
from ..completion import complete
from ..context import Ctx, handle_errors, pass_ctx
from ..jsontypes import dump
from ..services import athena as svc


@click.group()
def athena():
    """Athena: SQL over S3 data (tables come from Glue, see 'awsemu glue ls')."""


@athena.command(name="query")
@click.argument("sql", required=False)
@click.option("--file", "file_", type=click.File("r"), help="Read the SQL from a file ('-' = stdin).")
@click.option("--database", shell_complete=complete("glue-database"), help="The database unqualified tables are in.")
@click.option(
    "--workgroup",
    default=svc.DEFAULT_WORKGROUP,
    show_default=True,
    shell_complete=complete("workgroup"),
    help="The workgroup to run in.",
)
@click.option(
    "--output",
    metavar="S3_URL",
    help=f"Where Athena writes the results (default: the workgroup's, else {svc.DEFAULT_OUTPUT}).",
)
@click.option("--timeout", type=float, default=60, show_default=True, help="Seconds to wait for the query to finish.")
@click.option("--json", "as_json", is_flag=True, help="Print the result as JSON: columns and rows by column name.")
@click.option("--csv", "as_csv", is_flag=True, help="Print the rows as CSV, with a header line.")
@pass_ctx
@handle_errors
def query(c: Ctx, sql, file_, database, workgroup, output, timeout, as_json, as_csv):
    """Run a SQL statement and print its result: 'awsemu athena query "SELECT * FROM clicks" --database analytics'.

    Waits for the query to finish and exits 1 with Athena's reason if it fails. The emulator runs the SQL
    over the S3 objects the tables point at (csv, json, parquet) and writes the results as CSV to the output location.
    """
    if (sql is None) == (file_ is None):
        raise click.UsageError("give SQL or --file, not both" if sql is not None else "give SQL or --file")
    if as_json and as_csv:
        raise click.UsageError("--json and --csv can't be used together")
    result = svc.query(c.port, sql if file_ is None else file_.read(), database, workgroup, output, timeout)
    if as_json:
        ui.print_json(dump(result.out()))
    elif as_csv:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow([n for n, _ in result.columns])
        writer.writerows(["" if v is None else v for v in row] for row in result.rows)
    elif not result.columns:
        ui.success("Query succeeded (no result set)")
    else:
        ui.table([n for n, _ in result.columns], result.rows, empty="Query succeeded: no rows.")
        scanned = ui.human_size(result.scanned_bytes)
        ui.info(f"{len(result.rows)} row(s), {scanned} scanned, results in {result.output_location}")
