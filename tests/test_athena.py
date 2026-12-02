"""``awsemu athena`` with a fake Athena shaped like botocore's model (and like the emulator's answers)."""

import csv
import io
import json

import pytest
from botocore.exceptions import ClientError

from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.errors import RuntimeErrorWithHint, UsageError
from awsemu.services import athena as svc
from tests.test_ecr import conforms
from tests.test_services import FakeClient

OUTPUT = "s3://res/out/"


def info(name, type_):
    return {"CatalogName": "hive", "SchemaName": "", "TableName": "", "Name": name, "Label": name, "Type": type_}


def row(*values):
    return {"Data": [{} if v is None else {"VarCharValue": v} for v in values]}


def workgroup(name, output=None):
    config = {"ResultConfiguration": {"OutputLocation": output}} if output else {}
    return {"Name": name, "State": "ENABLED", "Configuration": config}


class Athena(FakeClient):
    """One query result (columns and rows; Athena sends the column names as the first row), paged like AWS."""

    def __init__(self, columns=(("n", "integer"), ("s", "varchar")), rows=(("1", "a"),), states=("SUCCEEDED",), **more):
        self.columns, self.rows = list(columns), [list(r) for r in rows]
        self.states = list(states)
        self.groups = {"primary": workgroup("primary"), "wg1": workgroup("wg1", "s3://res/wg1/")}
        self.reason = "TABLE_NOT_FOUND: line 1:15: Table 'x' does not exist"

        def start(QueryString, WorkGroup=None, **kw):
            if WorkGroup not in self.groups:
                raise ClientError(
                    {"Error": {"Code": "InvalidRequestException", "Message": "WorkGroup is not found."}}, "Start"
                )
            return {"QueryExecutionId": "q1"}

        def execution(QueryExecutionId):
            state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
            status = {"State": state, "SubmissionDateTime": "2026-12-02T20:00:00+00:00"}
            if state == "FAILED":
                status["StateChangeReason"] = self.reason
            return {
                "QueryExecution": {
                    "QueryExecutionId": QueryExecutionId,
                    "Status": status,
                    "Statistics": {"DataScannedInBytes": 43},
                    "ResultConfiguration": {"OutputLocation": f"{OUTPUT}{QueryExecutionId}.csv"},
                }
            }

        def results(QueryExecutionId, MaxResults=1000, NextToken=None):
            start_at = int(NextToken or 0)
            everything = ([row(*[n for n, _ in self.columns])] if self.columns else []) + [row(*r) for r in self.rows]
            page = everything[start_at : start_at + MaxResults]
            out = {
                "ResultSet": {
                    "Rows": page,
                    "ResultSetMetadata": {"ColumnInfo": [info(n, t) for n, t in self.columns]},
                }
            }
            if start_at + MaxResults < len(everything):
                out["NextToken"] = str(start_at + MaxResults)
            return out

        responses = {
            "start_query_execution": start,
            "get_query_execution": execution,
            "get_query_results": results,
            "get_work_group": lambda WorkGroup: {"WorkGroup": self.groups[WorkGroup]},
            "list_work_groups": lambda **kw: {"WorkGroups": [{"Name": n, "State": "ENABLED"} for n in self.groups]},
        }
        super().__init__(**{**responses, **more})

    def __getattr__(self, op):
        call = super().__getattr__(op)
        return lambda **kwargs: conforms("athena", op, call(**kwargs))


def call(f, op):
    return [kw for name, kw in f.calls if name == op]


@pytest.fixture
def athena(monkeypatch, running):
    f = Athena()
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    monkeypatch.setattr("time.sleep", lambda s: None)
    return f


# --------------------------------------------------------------------------- query


def test_query_strips_the_header_row_and_reports_types_and_bytes(athena):
    got = svc.query(9297, "SELECT 1 AS n, 'a' AS s", database="analytics")
    assert got.columns == [("n", "integer"), ("s", "varchar")] and got.rows == [["1", "a"]]
    assert (got.query_id, got.state, got.scanned_bytes, got.output_location) == (
        "q1",
        "SUCCEEDED",
        43,
        f"{OUTPUT}q1.csv",
    )
    assert call(athena, "start_query_execution") == [
        {
            "QueryString": "SELECT 1 AS n, 'a' AS s",
            "WorkGroup": "primary",
            "QueryExecutionContext": {"Database": "analytics"},
            "ResultConfiguration": {"OutputLocation": svc.DEFAULT_OUTPUT},
        }
    ]


def test_output_location_comes_from_the_option_then_the_workgroup_then_our_default(athena):
    svc.query(9297, "SELECT 1", output="s3://mine/x/")
    assert call(athena, "start_query_execution")[-1]["ResultConfiguration"] == {"OutputLocation": "s3://mine/x/"}
    svc.query(9297, "SELECT 1", workgroup="wg1")
    assert "ResultConfiguration" not in call(athena, "start_query_execution")[-1]


def test_a_data_row_that_looks_like_the_header_is_kept_and_nulls_are_none(athena):
    athena.rows = [
        ["n", "s"],
        [None, "x"],
    ]  # only Athena's own first row is the header
    assert svc.query(9297, "SELECT").rows == [["n", "s"], [None, "x"]]


def test_results_are_paged(athena, monkeypatch):
    monkeypatch.setattr(svc, "PAGE", 2)
    athena.rows = [[str(i), "x"] for i in range(5)]
    got = svc.query(9297, "SELECT")
    assert [r[0] for r in got.rows] == ["0", "1", "2", "3", "4"]
    assert len(call(athena, "get_query_results")) == 3


def test_a_statement_without_a_result_set_gives_no_columns(athena):
    athena.columns, athena.rows = [], []
    got = svc.query(9297, "CREATE EXTERNAL TABLE t (a int) LOCATION 's3://b/'")
    assert got.columns == [] and got.rows == []


def test_waits_for_the_query_to_finish(athena):
    athena.states = ["QUEUED", "RUNNING", "RUNNING", "SUCCEEDED"]
    assert svc.query(9297, "SELECT").state == "SUCCEEDED"
    assert len(call(athena, "get_query_execution")) == 4


def test_failed_and_cancelled_queries_say_why(athena):
    athena.states = ["RUNNING", "FAILED"]
    with pytest.raises(RuntimeErrorWithHint, match="query failed: TABLE_NOT_FOUND") as info:
        svc.query(9297, "SELECT * FROM x")
    assert info.value.hint == "Query id: q1" and not call(athena, "get_query_results")
    athena.states = ["CANCELLED"]
    with pytest.raises(RuntimeErrorWithHint, match="query cancelled: no reason given"):
        svc.query(9297, "SELECT 1")


def test_a_query_that_never_ends_times_out_with_its_id(athena):
    athena.states = ["RUNNING"]
    with pytest.raises(RuntimeErrorWithHint, match="query q1 didn't finish in 0s"):
        svc.query(9297, "SELECT 1", timeout=0)


def test_athenas_own_errors_pass_through(athena):
    with pytest.raises(ClientError, match="WorkGroup is not found"):
        svc.query(9297, "SELECT 1", workgroup="nope", output=OUTPUT)


# --------------------------------------------------------------------------- the command


def test_cli_prints_a_table(runner, athena):
    out = runner.invoke(cli, ["athena", "query", "SELECT 1"]).output
    assert "n" in out and "s" in out and "a" in out and "1 row(s), 43 B scanned" in out and f"{OUTPUT}q1.csv" in out


def test_cli_no_rows_and_no_result_set(runner, athena):
    athena.rows = []
    assert "no rows" in runner.invoke(cli, ["athena", "query", "SELECT 1"]).output
    athena.columns = []
    assert "no result set" in runner.invoke(cli, ["athena", "query", "CREATE TABLE x"]).output


def test_cli_json(runner, athena):
    athena.rows = [["1", "a"], ["2", None]]
    assert json.loads(runner.invoke(cli, ["athena", "query", "SELECT 1", "--json"]).output) == {
        "query_id": "q1",
        "state": "SUCCEEDED",
        "scanned_bytes": 43,
        "output_location": f"{OUTPUT}q1.csv",
        "columns": [{"name": "n", "type": "integer"}, {"name": "s", "type": "varchar"}],
        "rows": [{"n": "1", "s": "a"}, {"n": "2", "s": None}],
    }


def test_cli_csv(runner, athena):
    athena.rows = [["1", "a,b"], ["2", None]]
    out = runner.invoke(cli, ["athena", "query", "SELECT 1", "--csv"]).output
    assert list(csv.reader(io.StringIO(out))) == [["n", "s"], ["1", "a,b"], ["2", ""]]


def test_cli_sql_from_a_file_or_stdin(runner, athena, tmp_path):
    path = tmp_path / "q.sql"
    path.write_text("SELECT 1 AS n\n")
    assert runner.invoke(cli, ["athena", "query", "--file", str(path)]).exit_code == 0
    assert runner.invoke(cli, ["athena", "query", "--file", "-"], input="SELECT 2\n").exit_code == 0
    assert [kw["QueryString"] for kw in call(athena, "start_query_execution")] == ["SELECT 1 AS n\n", "SELECT 2\n"]


def test_cli_options_reach_the_query(runner, athena):
    args = ["athena", "query", "SELECT 1", "--database", "d", "--workgroup", "wg1", "--output", OUTPUT]
    assert runner.invoke(cli, args).exit_code == 0
    assert call(athena, "start_query_execution")[0] == {
        "QueryString": "SELECT 1",
        "WorkGroup": "wg1",
        "QueryExecutionContext": {"Database": "d"},
        "ResultConfiguration": {"OutputLocation": OUTPUT},
    }


@pytest.mark.parametrize(
    "args, message",
    [
        ([], "give SQL or --file"),
        (["SELECT 1", "--file", "-"], "give SQL or --file, not both"),
        (["SELECT 1", "--json", "--csv"], "--json and --csv can't be used together"),
    ],
)
def test_cli_usage_errors(runner, athena, args, message):
    res = runner.invoke(cli, ["athena", "query", *args], input="")
    assert res.exit_code == 2 and message in res.output


def test_cli_failed_query_exits_1_with_the_reason(runner, athena):
    athena.states = ["FAILED"]
    res = runner.invoke(cli, ["athena", "query", "SELECT * FROM x"])
    assert res.exit_code == 1 and "TABLE_NOT_FOUND" in res.output and "q1" in res.output


# --------------------------------------------------------------------------- registry hooks


def test_workgroups_details_and_describe(monkeypatch):
    f = Athena()
    assert svc.names(f) == ["primary", "wg1"]
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    arn = "arn:aws:athena:us-east-1:000000000000:workgroup/wg1"
    assert (
        svc.describe(parse_arn(arn), 9297, arn)["Configuration"]["ResultConfiguration"]["OutputLocation"]
        == "s3://res/wg1/"
    )
    with pytest.raises(UsageError):
        svc.describe(parse_arn("arn:aws:athena:us-east-1:000000000000:datacatalog/x"), 9297, "x")


def test_workgroup_names_follow_the_next_token():
    pages = iter([{"WorkGroups": [{"Name": "a"}], "NextToken": "t"}, {"WorkGroups": [{"Name": "b"}]}])
    f = Athena(list_work_groups=lambda **kw: next(pages))
    assert svc.names(f) == ["a", "b"]


# --------------------------------------------------------------------------- botocore


def test_every_operation_awsemu_calls_exists_in_botocore_with_those_arguments(athena, monkeypatch):
    import botocore.session
    from botocore import xform_name

    monkeypatch.setattr(svc, "PAGE", 1)
    svc.query(9297, "SELECT 1", database="d")
    svc.query(9297, "SELECT 1", workgroup="wg1")
    svc.names(athena)
    svc.details(9297, "primary")
    model = botocore.session.get_session().get_service_model("athena")
    ops = {xform_name(n): n for n in model.operation_names}
    asked = {name for name, _ in athena.calls}
    assert {"start_query_execution", "get_query_execution", "get_query_results", "get_work_group"} <= asked
    for name, kwargs in athena.calls:
        assert name in ops, f"athena has no operation {name}"
        assert set(kwargs) <= set(model.operation_model(ops[name]).input_shape.members)


def test_emulator_clients_speak_json_to_athena_whatever_botocore_ships():
    """botocore 1.44.18 moved Athena to rest-json, which the emulator rejects; awsemu ships the json model."""
    from awsemu import clients

    session = clients._session_for("k", "s")
    model = session.client("athena", region_name="us-east-1").meta.service_model
    assert model.protocol == "json" and "StartQueryExecution" in model.operation_names
    assert session.client("sqs", region_name="us-east-1").meta.service_model.service_name == "sqs"  # others: botocore's
    assert (clients.MODELS / "athena" / "2017-05-18" / "service-2.json.gz").is_file()
