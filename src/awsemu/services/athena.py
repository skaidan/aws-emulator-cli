"""Amazon Athena: workgroups, and running a query to its end (the emulator really executes SQL over S3 data)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from ..waiting import poll
from . import COMPLETE_MAX, Service, clean, names_snapshot

DEFAULT_WORKGROUP = "primary"
DEFAULT_OUTPUT = "s3://awsemu-athena-results/"  # the emulator creates the bucket when a query's results go there
PAGE = 1000  # rows GetQueryResults gives at most
NO_SEED = "workgroups are infrastructure; tables come from glue_databases"
FINAL = ("SUCCEEDED", "FAILED", "CANCELLED")


@dataclass
class ColumnOut:
    """One column of ``awsemu athena query --json``."""

    name: str
    type: str


@dataclass
class QueryOut:
    """What ``awsemu athena query --json`` prints."""

    query_id: str
    state: str
    scanned_bytes: int
    output_location: str
    columns: list[ColumnOut]
    rows: list[dict[str, str | None]]  # by column name (a repeated name keeps its last value)


@dataclass
class QueryResult:
    columns: list[tuple[str, str]]  # (name, Athena type)
    rows: list[list[str | None]]  # NULL is None; everything else is text
    query_id: str
    state: str
    scanned_bytes: int
    output_location: str

    def out(self) -> QueryOut:
        names = [n for n, _ in self.columns]
        return QueryOut(
            self.query_id,
            self.state,
            self.scanned_bytes,
            self.output_location,
            [ColumnOut(n, t) for n, t in self.columns],
            [dict(zip(names, row, strict=False)) for row in self.rows],
        )


def names(c: Any) -> list[str]:
    """Every workgroup's name (boto3 has no paginator for this call)."""
    out: list[str] = []
    token: dict[str, str] = {}
    while True:
        page = c.list_work_groups(**token)
        out += [w["Name"] for w in page.get("WorkGroups", [])]
        if not page.get("NextToken"):
            return out
        token = {"NextToken": page["NextToken"]}


def details(port: int, name: str) -> Any:
    return clean(clients.client("athena", port).get_work_group(WorkGroup=name))["WorkGroup"]


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:athena:REGION:ACCOUNT:workgroup/NAME``."""
    if a.kind == "workgroup" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no workgroup in {full}", "Use arn:aws:athena:REGION:ACCOUNT:workgroup/NAME.")


def _output(c: Any, workgroup: str) -> dict[str, Any]:
    """The ``ResultConfiguration`` to send: ours only when the workgroup has no output location of its own."""
    config = c.get_work_group(WorkGroup=workgroup)["WorkGroup"].get("Configuration", {})
    if config.get("ResultConfiguration", {}).get("OutputLocation"):
        return {}
    return {"ResultConfiguration": {"OutputLocation": DEFAULT_OUTPUT}}


def _wait(c: Any, query_id: str, timeout: float) -> dict[str, Any]:
    def check() -> dict[str, Any] | None:
        found: dict[str, Any] = c.get_query_execution(QueryExecutionId=query_id)["QueryExecution"]
        return found if found["Status"]["State"] in FINAL else None

    done = poll(check, timeout=timeout, interval=0.2, factor=1.5, max_interval=1.0)
    if done is None:
        raise RuntimeErrorWithHint(
            f"query {query_id} didn't finish in {timeout:g}s", "Raise --timeout, or look at it again later."
        )
    return done


def _cell(datum: dict[str, Any]) -> str | None:
    return datum.get("VarCharValue")


def _results(c: Any, query_id: str) -> tuple[list[tuple[str, str]], list[list[str | None]]]:
    """Columns and rows of a finished query. Athena sends the column names as the first row of the first page."""
    columns: list[tuple[str, str]] = []
    rows: list[list[str | None]] = []
    token: dict[str, str] = {}
    while True:
        page = c.get_query_results(QueryExecutionId=query_id, MaxResults=PAGE, **token)
        if not token:
            columns = [(i["Name"], i["Type"]) for i in page["ResultSet"]["ResultSetMetadata"]["ColumnInfo"]]
        batch = [[_cell(d) for d in r["Data"]] for r in page["ResultSet"]["Rows"]]
        if not token and batch and batch[0] == [n for n, _ in columns]:
            batch = batch[1:]
        rows += batch
        if not page.get("NextToken"):
            return columns, rows
        token = {"NextToken": page["NextToken"]}


def query(
    port: int,
    sql: str,
    database: str | None = None,
    workgroup: str = DEFAULT_WORKGROUP,
    output: str | None = None,
    timeout: float = 60,
) -> QueryResult:
    """Run ``sql`` and wait for it. Raises with Athena's reason when it fails; DDL gives no columns and no rows."""
    c = clients.client("athena", port)
    args: dict[str, Any] = {"QueryString": sql, "WorkGroup": workgroup}
    if database:
        args["QueryExecutionContext"] = {"Database": database}
    if output:
        args["ResultConfiguration"] = {"OutputLocation": output}
    else:
        args.update(_output(c, workgroup))
    query_id = c.start_query_execution(**args)["QueryExecutionId"]
    done = _wait(c, query_id, timeout)
    status = done["Status"]
    if status["State"] != "SUCCEEDED":
        reason = status.get("StateChangeReason", "no reason given")
        raise RuntimeErrorWithHint(f"query {status['State'].lower()}: {reason}", f"Query id: {query_id}")
    columns, rows = _results(c, query_id)
    return QueryResult(
        columns,
        rows,
        query_id,
        status["State"],
        done.get("Statistics", {}).get("DataScannedInBytes", 0),
        done.get("ResultConfiguration", {}).get("OutputLocation", ""),
    )


SERVICE = Service(
    name="athena",
    label="Athena workgroups",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("workgroup", names),
    completions={"workgroup": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "apply": NO_SEED,
        "export": NO_SEED,
        "seed_import": NO_SEED,
        "cost": "Athena bills per TB scanned, which only a response body shows (the proxy's log of calls has none)",
    },
)
