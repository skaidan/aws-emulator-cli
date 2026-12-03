"""awsemu check: the scanner, the cross-reference with the fidelity tests, the command."""

import gzip
import json
import textwrap

import pytest

from awsemu import check as chk
from awsemu import fidelity as fid
from awsemu import scan as sc
from awsemu.cli import cli
from awsemu.services.cloudformation import GAP

from .schema_check import validate

DDB = "com.amazonaws.dynamodb#DynamoDB_20120810"
SQS = "com.amazonaws.sqs#AmazonSQS"
SFN = "com.amazonaws.sfn#AWSStepFunctions"
LOGS = "com.amazonaws.cloudwatchlogs#Logs_20140328"
CFN = "com.amazonaws.cloudformation#CloudFormation"
SNS = "com.amazonaws.sns#AmazonSimpleNotificationService"
KINESIS = "com.amazonaws.kinesis#Kinesis_20131202"
S3 = "com.amazonaws.s3#AmazonS3"


def wire(uid, outcome, service, *ops, failed=None, **detail):
    steps = [{"operation": op, "outcome": "mismatch" if op == failed else "pass"} for op in ops]
    d = {"steps": steps, **detail}
    if failed:
        d.update(operation=failed, failedStep=ops.index(failed) + 1, totalSteps=len(ops))
    else:
        d["operation"] = ops[0]
    return {"unitId": uid, "kind": "wire", "outcome": outcome, "services": [service], "detail": d}


def behavioral(uid, outcome, *services):
    return {
        "unitId": uid,
        "kind": "behavioral",
        "outcome": outcome,
        "services": list(services),
        "detail": {"checkId": uid},
    }


SCORES = {
    "commit": "abc",
    "schemaVersion": 1,
    "scoredAt": "2026-11-16T10:00:00+00:00",
    "units": [
        wire(
            "ddb-tx-1",
            "fail",
            DDB,
            "CreateTable",
            "TransactWriteItems",
            failed="TransactWriteItems",
            mismatch="status",
            expected={"status": 400, "errorCode": "ValidationException"},
            actual={"status": 200},
        ),
        wire("ddb-tx-2", "pass", DDB, "CreateTable", "TransactWriteItems"),
        wire(
            "ddb-get-1",
            "fail",
            DDB,
            "CreateTable",
            "GetItem",
            failed="CreateTable",
            mismatch="body",
            expected={"status": 400, "errorCode": "ValidationException"},
            actual={"status": 400, "errorCode": "ValidationException"},
        ),
        wire("sqs-send-1", "pass", SQS, "CreateQueue", "SendMessage"),
        behavioral("dynamodb.orders-flow", "fail", DDB),
        behavioral("dynamodb.big-flow", "fail", DDB),
        behavioral("sqs.queue-flow", "pass", SQS),
        behavioral("stepfunctions.start", "pass", SFN),
        behavioral("logs.put", "pass", LOGS),
        behavioral("cloudformation__dynamodb.cfn-table", "fail", CFN, DDB),
        behavioral("cloudformation__dynamodb.cfn-table-ok", "pass", CFN, DDB),
        behavioral("sns.publish", "pass", SNS),
        behavioral("kinesis.put", "pass", KINESIS),
        behavioral("s3.put", "pass", S3),
        {"unitId": "skipped-one", "kind": "wire", "outcome": "skipped", "services": [DDB]},
    ],
}

MANIFEST = [
    {
        "check_id": "dynamodb.orders-flow",
        "service": "dynamodb",
        "labels": ["plane:data"],
        "path": "behavioral/dynamodb/check_orders_flow.py",
        "operations": ["dynamodb:GetItem", "dynamodb:TransactWriteItems", "sts:GetCallerIdentity"],
    },
    {
        "check_id": "dynamodb.big-flow",
        "service": "dynamodb",
        "labels": ["plane:data"],
        "path": "behavioral/dynamodb/check_big_flow.py",
        "operations": ["dynamodb:GetItem", "dynamodb:CreateBackup", "dynamodb:Scan"],
    },
    {
        "check_id": "sqs.queue-flow",
        "service": "sqs",
        "labels": [],
        "path": "behavioral/sqs/x.py",
        "operations": ["sqs:CreateQueue", "sqs:SendMessage", "sqs:ReceiveMessage"],
    },
    {
        "check_id": "stepfunctions.start",
        "service": "stepfunctions",
        "labels": [],
        "path": "p",
        "operations": ["stepfunctions:StartExecution"],
    },
    {"check_id": "logs.put", "service": "logs", "labels": [], "path": "p", "operations": ["logs:PutLogEvents"]},
    {
        "check_id": "cloudformation__dynamodb.cfn-table",
        "service": "cloudformation__dynamodb",
        "labels": [],
        "path": "p",
        "operations": ["cloudformation:CreateStack"],
    },
    {
        "check_id": "cloudformation__dynamodb.cfn-table-ok",
        "service": "cloudformation__dynamodb",
        "labels": [],
        "path": "p",
        "operations": ["cloudformation:CreateStack"],
    },
    {"check_id": "sns.publish", "service": "sns", "labels": [], "path": "p", "operations": ["sns:Publish"]},
    {"check_id": "kinesis.put", "service": "kinesis", "labels": [], "path": "p", "operations": ["kinesis:PutRecord"]},
    {"check_id": "s3.put", "service": "s3", "labels": [], "path": "p", "operations": ["s3:PutObject", "s3:GetObject"]},
]

FILES = {
    "app/orders.py": """
        import boto3
        ddb = boto3.client("dynamodb")
        sqs = boto3.client(service_name="sqs")
        def place():
            ddb.transact_write_items(TransactItems=[])
            sqs.send_message(QueueUrl="q", MessageBody="m")
            {}.update(a=1)
    """,
    "app/repo.py": """
        class Repo:
            def get(self, table, k):
                return table.get_item(Key=k)
    """,
    "web/index.ts": """
        import { SFNClient, StartExecutionCommand } from "@aws-sdk/client-sfn";
        import { CloudWatchLogsClient, PutLogEventsCommand } from "@aws-sdk/client-cloudwatch-logs";
        await sfn.send(new StartExecutionCommand({}));
    """,
    "web/legacy.js": """
        const AWS = require('aws-sdk');
        const s3 = new AWS.S3();
        s3.putObject({}).promise();
    """,
    "svc/Main.java": """
        import software.amazon.awssdk.services.sns.SnsClient;
        class Main { void f(SnsClient sns) { sns.publish(PublishRequest.builder().build()); } }
    """,
    "svc/main.go": """
        import "github.com/aws/aws-sdk-go-v2/service/kinesis"
        func f(c *kinesis.Client) { c.PutRecord(ctx, &kinesis.PutRecordInput{}) }
    """,
    "infra/main.tf": """
        resource "aws_dynamodb_table" "orders" {}
        resource "aws_cloudwatch_event_rule" "nightly" {}
        data "aws_caller_identity" "me" {}
    """,
    "infra/template.yaml": """
        Resources:
          Table:
            Type: AWS::DynamoDB::Table
          Fn:
            Type: "AWS::Serverless::Function"
    """,
    "cdk/stack.py": """
        from aws_cdk import Stack, aws_sqs as sqs, aws_stepfunctions_tasks as tasks
    """,
    "node_modules/pkg/index.js": """
        import { S3Client, DeleteBucketCommand } from "@aws-sdk/client-s3";
    """,
    "README.md": "boto3.client('dynamodb').delete_table()",
}


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    for name, text in FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text).lstrip())
    return root


@pytest.fixture
def index():
    return chk.Index(SCORES, MANIFEST)


def test_names_resolve_every_spelling(index):
    n = index.names
    assert n.resolve("cloudwatch-logs") == n.resolve("CloudWatchLogs") == n.resolve("logs") == "logs"
    assert n.resolve("sfn") == n.resolve("StepFunctions") == n.resolve("states") == "stepfunctions"
    assert n.resolve("DynamoDB") == "dynamodb"
    assert n.resolve("nonsense") is None
    assert sc.score_name("logs") == "cloudwatchlogs"
    assert sc.score_name("cognito-identity") == "cognitoidentity"


def test_index_reads_wire_and_manifest_operations(index):
    tests = {t.id: t for t in index.tests}
    assert "skipped-one" not in tests
    assert tests["ddb-tx-1"].ops == {"dynamodb:CreateTable", "dynamodb:TransactWriteItems"}
    assert tests["ddb-tx-1"].failed_at == "dynamodb:TransactWriteItems"
    assert tests["dynamodb.orders-flow"].path == "behavioral/dynamodb/check_orders_flow.py"
    assert tests["logs.put"].services == {"logs"}
    assert index.resolve_call("transact_write_items", {"dynamodb"}) == ["dynamodb:TransactWriteItems"]
    assert index.resolve_call("PutRecordInput"[:-5], {"kinesis"}) == ["kinesis:PutRecord"]


def test_scan_finds_code_and_infrastructure(project, index):
    result = sc.scan([project], index.known_services)
    assert "node_modules/pkg/index.js" not in result.by_file
    assert "README.md" not in result.by_file
    assert set(result.by_file["app/orders.py"].services) == {"dynamodb", "sqs"}
    assert set(result.by_file["web/index.ts"].services) == {"stepfunctions", "logs"}
    assert set(result.by_file["web/legacy.js"].services) == {"s3"}
    iac = result.iac()
    assert {t for t, _ in iac["dynamodb"]} == {"aws_dynamodb_table", "AWS::DynamoDB::Table"}
    assert {t for t, _ in iac["lambda"]} == {"AWS::Serverless::Function"}
    assert "sts" in iac
    assert "events" not in iac  # not in this (synthetic) manifest, so not a known service
    assert {t for t, _ in iac["sqs"]} == {"cdk:sqs"}
    assert {t for t, _ in iac["stepfunctions"]} == {"cdk:stepfunctions_tasks"}
    assert result.sources == {"python", "node", "java", "go", "terraform", "cloudformation", "cdk"}


def test_analyze_lists_known_differences(project, index):
    result = sc.scan([project], index.known_services)
    report = chk.analyze(result, index, "v1.0.385", "v1.0.0")
    ops = {o.operation: o for o in report.operations}
    assert set(ops) == {
        "dynamodb:TransactWriteItems",
        "dynamodb:GetItem",
        "sqs:SendMessage",
        "stepfunctions:StartExecution",
        "sns:Publish",
        "kinesis:PutRecord",
        "s3:PutObject",
    }
    assert "logs:PutLogEvents" not in ops  # imported, never sent
    assert [loc.file for loc in ops["dynamodb:GetItem"].locations] == ["app/repo.py"]  # client made elsewhere

    tx = ops["dynamodb:TransactWriteItems"]
    assert (tx.tests, tx.passed) == (3, 1)
    diffs = {d.test.id: d for d in tx.differences}
    assert diffs["ddb-tx-1"].at_operation and not diffs["ddb-tx-1"].matches_usage
    # calls GetItem + TransactWriteItems (+ sts, ignored): all things the project calls
    assert diffs["dynamodb.orders-flow"].matches_usage and not diffs["dynamodb.orders-flow"].at_operation
    assert tx.other_failing == 0

    get = ops["dynamodb:GetItem"]
    assert {d.test.id for d in get.differences} == {"dynamodb.orders-flow"}
    assert get.other_failing == 2  # fails at CreateTable / uses operations the project doesn't
    assert report.operations[0].operation == "dynamodb:TransactWriteItems"  # most differences first

    services = {s.service: s for s in report.services}
    assert services["dynamodb"].sources == ["cloudformation", "python", "terraform"]
    assert (services["dynamodb"].cfn_passed, services["dynamodb"].cfn_tests) == (1, 2)

    data = report.as_dict(limit=1)
    first = data["operations"][0]
    assert len(first["differences"]) == 1 and first["differences"][0]["test"] == "ddb-tx-1"
    assert first["differences"][0]["expected"] == "400 ValidationException"
    assert data["summary"] == {
        "operations": 7,
        "services": len(report.services),
        "operations_with_differences": 2,
        "differences": 2,  # orders-flow is in both
        "explained_by_issues": None,
        "fixed_in_latest": None,
        "latest": None,
    }


def test_differences_link_to_the_tests_version(project, index):
    report = chk.analyze(sc.scan([project], index.known_services), index, "v1.0.385", "v1.0.0")
    links = [d["url"] for o in report.as_dict()["operations"] for d in o["differences"] if d["url"]]
    assert links[0] == (
        "https://github.com/aws/aws-emulator-evaluation-suite/blob/v1.0.0/behavioral/dynamodb/check_orders_flow.py"
    )


def test_manifest_download_and_cache(isolated_home, monkeypatch):
    calls = []
    body = "\n".join(json.dumps(r) for r in MANIFEST).encode()

    def fake_get(url, accept="", gzip_ok=False):
        calls.append(url)
        return body

    monkeypatch.setattr(fid, "_get", fake_get)
    assert len(chk.load_manifest("v1.0.0")) == len(MANIFEST)
    assert len(chk.load_manifest("v1.0.0")) == len(MANIFEST)  # cached: tags don't change
    assert calls == ["https://raw.githubusercontent.com/aws/aws-emulator-evaluation-suite/v1.0.0/manifest.jsonl"]

    def offline(*a, **k):
        raise fid.FidelityError("couldn't reach GitHub")

    monkeypatch.setattr(fid, "_get", offline)
    assert len(chk.load_manifest("v1.0.0", refresh=True)) == len(MANIFEST)  # old copy beats nothing
    with pytest.raises(fid.FidelityError):
        chk.load_manifest("main")


def test_latest_suite_version(isolated_home, monkeypatch):
    calls = []

    def fake_get(url, accept="", gzip_ok=False):
        calls.append(url)
        return json.dumps([{"name": "v1.2.0"}, {"name": "v1.10.0"}, {"name": "nightly"}]).encode()

    monkeypatch.setattr(fid, "_get", fake_get)
    assert chk.latest_suite_version() == "v1.10.0"
    assert chk.latest_suite_version() == "v1.10.0"  # cached for a day
    assert len(calls) == 1

    (fid.cache_dir() / "suite-tags.json").unlink()
    monkeypatch.setattr(fid, "_get", lambda *a, **k: (_ for _ in ()).throw(fid.FidelityError("offline")))
    assert chk.latest_suite_version() is None  # the command then falls back to main


def test_bad_manifest_is_reported():
    with pytest.raises(fid.FidelityError, match="line 2"):
        chk.parse_manifest(b'{"check_id": "a", "operations": []}\nnot json\n')


def test_wire_rows_are_skipped():
    wire = b'{"fixture_id": "w", "kind": "wire", "operations": ["s3:GetObject"], "path": "wire/w.json"}\n'
    both = b'{"check_id": "b", "fixture_id": "w2", "operations": []}\n'
    rows = chk.parse_manifest(wire + b'{"check_id": "a", "operations": []}\n' + both)
    assert [r["check_id"] for r in rows] == ["a", "b"]
    with pytest.raises(fid.FidelityError, match="no check_id/operations"):
        chk.parse_manifest(b'{"path": "x"}\n')
    with pytest.raises(fid.FidelityError, match="no check_id/operations"):
        chk.parse_manifest(b'{"check_id": "a"}\n')


def test_command_text(runner, cached, project):
    result = runner.invoke(cli, ["check", str(project), "--no-explain"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert "v1.0.385" in out and "fidelity tests  v1.0.0" in out
    assert "dynamodb:TransactWriteItems" in out
    assert "ddb-tx-1  fails here (step 2/2): AWS 400 ValidationException, emulator 200" in out
    assert "dynamodb.orders-flow  fails; calls only operations you use" in out
    assert "2 of 7 operation(s) you use have known differences (2 failing test(s))" in out
    assert "aws_dynamodb_table (infra/main.tf)" in out


def test_command_json_and_strict(runner, cached, project):
    result = runner.invoke(cli, ["check", str(project), "--json", "--no-explain"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["release"] == "v1.0.385" and data["suite"] == "v1.0.0"
    assert data["summary"]["operations_with_differences"] == 2
    validate("check", data)

    strict = runner.invoke(cli, ["check", str(project), "--strict", "--no-explain"])
    assert strict.exit_code == 1
    clean = runner.invoke(cli, ["check", str(project / "svc"), "--strict", "--no-explain"])
    assert clean.exit_code == 0, clean.output
    assert "No known differences for the 2 operation(s) you use" in clean.output


def test_command_warns_about_cloudformation_types_the_emulator_doesnt_create(runner, cached, project):
    (project / "infra" / "stack.yaml").write_text(
        "Resources:\n  Q:\n    Type: AWS::Kinesis::Stream\n  C:\n    Type: AWS::Kinesis::StreamConsumer\n"
    )
    result = runner.invoke(cli, ["check", str(project), "--no-explain"])
    assert result.exit_code == 0, result.output
    assert f"AWS::Kinesis::StreamConsumer (infra/stack.yaml:5): {GAP}" in result.output
    assert result.output.count("Seeds are more reliable") == 1  # only the consumer

    data = json.loads(runner.invoke(cli, ["check", str(project), "--json", "--no-explain"]).output)
    validate("check", data)
    kinesis = next(s for s in data["services"] if s["service"] == "kinesis")
    assert {r["type"]: r.get("known_gap") for r in kinesis["resources"]} == {
        "AWS::Kinesis::Stream": None,
        "AWS::Kinesis::StreamConsumer": GAP,
    }


def test_command_local_manifest_file(runner, cached, project, tmp_path):
    path = tmp_path / "manifest.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in MANIFEST))
    result = runner.invoke(cli, ["check", str(project / "app"), "--manifest", str(path), "--json", "--no-explain"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["suite"] == "manifest.jsonl"


def test_command_nothing_found(runner, cached, tmp_path):
    (tmp_path / "empty").mkdir()
    result = runner.invoke(cli, ["check", str(tmp_path / "empty"), "--no-explain"])
    assert result.exit_code == 0
    assert "found no AWS SDK calls" in result.output


def test_release_defaults_to_the_project_pin(runner, cached, project, monkeypatch):
    d = fid.cache_dir()
    other = {**SCORES, "units": [u for u in SCORES["units"] if u["unitId"] != "ddb-tx-1"]}
    (d / "v1.0.390.json.gz").write_bytes(gzip.compress(json.dumps(other).encode()))
    (d / "suite-tags.json").write_text(json.dumps({"latest": "v1.0.0"}))
    (project / "awsemu.toml").write_text('emulator_version = "1.0.390"\n')
    monkeypatch.chdir(project)
    result = runner.invoke(cli, ["check", "--json", "--no-explain"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["release"] == "v1.0.390"
    assert data["suite"] == "v1.0.0"  # the release doesn't say -> the newest tests version
    ids = {d["test"] for o in data["operations"] for d in o["differences"]}
    assert "ddb-tx-1" not in ids


def test_fidelity_compare(runner, cached, project, monkeypatch):
    newer = json.loads(json.dumps(SCORES))
    for u in newer["units"]:
        if u["unitId"] == "ddb-tx-1":
            u["outcome"] = "pass"
        if u["unitId"] == "sqs-send-1":
            u["outcome"] = "fail"
    newer["units"].append(behavioral("dynamodb.new-one", "fail", DDB))
    newer["units"] = [u for u in newer["units"] if u["unitId"] != "s3.put"]
    (fid.cache_dir() / "v1.0.390.json.gz").write_bytes(gzip.compress(json.dumps(newer).encode()))

    changes = fid.compare(SCORES, newer)
    assert changes["dynamodb"].fixed == ["ddb-tx-1"]
    assert changes["dynamodb"].added_failing == ["dynamodb.new-one"]
    assert changes["sqs"].regressed == ["sqs-send-1"]
    assert changes["s3"].removed == ["s3.put"]
    assert changes["dynamodb"].before == (1, 5) and changes["dynamodb"].after == (2, 6)
    assert not changes["sns"].changed

    result = runner.invoke(cli, ["fidelity", "--compare", "1.0.390"])
    assert result.exit_code == 0, result.output
    assert "Regressed (passed before, fail now): 1" in result.output
    assert "sqs  sqs-send-1" in result.output
    assert "sns" not in result.output  # unchanged services are left out

    result = runner.invoke(cli, ["fidelity", "--compare", "1.0.390", "--json", "sqs", "sns"])
    data = json.loads(result.output)
    assert set(data["services"]) == {"sqs", "sns"}
    assert data["services"]["sqs"]["regressed"] == ["sqs-send-1"]
    assert data["from"] == {"release": "v1.0.385", "suite": "v1.0.0"}

    monkeypatch.chdir(project / "svc")
    mine = runner.invoke(cli, ["fidelity", "--compare", "1.0.390", "--mine", "--json"])
    assert mine.exit_code == 0, mine.output
    assert set(json.loads(mine.output)["services"]) == {"kinesis", "sns"}

    assert runner.invoke(cli, ["fidelity", "sqs", "--failures", "--compare", "1.0.390"]).exit_code == 2


def _calls_log(path, *calls):
    path.write_text(
        "".join(
            json.dumps({"id": i + 1, "service": s, "operation": op, "resource": "", "status": 200, "error": None})
            + "\n"
            for i, (s, op) in enumerate(calls)
        )
    )
    return path


def test_scan_from_calls(index, tmp_path):
    calls = [
        json.loads(line)
        for line in _calls_log(
            tmp_path / "calls.jsonl",
            ("dynamodb", "TransactWriteItems"),
            ("dynamodb", "TransactWriteItems"),
            ("logs", "PutLogEvents"),
            ("dynamodb", "DescribeLimits"),
            ("", ""),
        )
        .read_text()
        .splitlines()
    ]
    result, unknown = chk.scan_from_calls(calls, index)
    report = chk.analyze(result, index, "v1.0.385", "v1.0.0")
    ops = {o.operation: o for o in report.operations}
    assert set(ops) == {"dynamodb:TransactWriteItems", "logs:PutLogEvents"}  # what was really called
    assert ops["dynamodb:TransactWriteItems"].locations[0].file == "calls.jsonl"
    assert unknown == ["dynamodb:DescribeLimits"]  # called, but no fidelity test knows it
    assert result.sources == {"proxy calls"} and result.files == 5


def test_command_from_calls(runner, cached, tmp_path, monkeypatch):
    from awsemu import proxy as px

    px.ProxyFiles(9297).dir.mkdir(parents=True)
    log = _calls_log(px.ProxyFiles(9297).calls, ("dynamodb", "TransactWriteItems"), ("sqs", "SendMessage"))
    result = runner.invoke(cli, ["check", "--from-calls", "--no-explain"])
    assert result.exit_code == 0, result.output
    assert "2 call(s) in calls.jsonl" in result.output and "dynamodb:TransactWriteItems" in result.output
    data = json.loads(runner.invoke(cli, ["check", "--calls-file", str(log), "--json", "--no-explain"]).output)
    assert {o["operation"] for o in data["operations"]} == {"dynamodb:TransactWriteItems", "sqs:SendMessage"}
    assert runner.invoke(cli, ["check", "--from-calls", str(tmp_path)]).exit_code == 2
    log.write_text("")
    empty = runner.invoke(cli, ["check", "--from-calls", "--no-explain"])
    assert empty.exit_code == 1 and "no calls" in empty.output


def test_line_matches_newline_count():
    text = "ab\n\ncd\nef\n"
    for pos in range(len(text) + 1):
        assert sc._line(text, pos) == text.count("\n", 0, pos) + 1


# --- found by mutation testing (mutmut) ---------------------------------------------

KNOWN = {"sqs", "dynamodb", "s3", "lambda", "stepfunctions", "cognito-identity", "cognito-idp", "elbv2", "sns", "logs"}


def where(usage):
    return {s: [(loc.file, loc.line, loc.source) for loc in locs] for s, locs in usage.services.items()}


def calls(usage):
    return [(name, loc.file, loc.line, loc.source) for name, loc in usage.calls]


def test_scan_says_where_each_service_and_call_is(tmp_path):
    (tmp_path / "app.py").write_text('import boto3\n\nq = boto3.client("sqs")\nq.send_message(QueueUrl=u)\n')
    (tmp_path / "web.mjs").write_text(
        'import {SQSClient} from "@aws-sdk/client-sqs";\n'
        'import {DynamoDBDocumentClient, PutCommand} from "@aws-sdk/lib-dynamodb";\n'
        "const a = new PutCommand({});\n"
        "const b = new GetCommand({});\n"
        "const c = new SendMessageCommand({});\n"
    )
    (tmp_path / "old.js").write_text(
        'const AWS = require("aws-sdk");\n'
        "const s3 = new AWS.S3();\n"
        "const doc = new AWS.DynamoDB.DocumentClient();\n"
        "s3.getObject({});\n"
        "doc.put({});\n"
        "doc.batchWrite({});\n"
        "doc.nothing({});\n"
    )
    (tmp_path / "clients.js").write_text('const s = require("aws-sdk/clients/sqs");\nnew s();\n')
    (tmp_path / "plain.js").write_text('const AWS = require("aws-sdk");\nnew Thing().put({});\n')
    (tmp_path / "App.java").write_text(
        "package x;\nimport software.amazon.awssdk.services.sqs.SqsClient;\n"
        "SendMessageRequest r;\nclient.sendMessage(r);\n"
    )
    (tmp_path / "main.go").write_text(
        'package main\nimport "github.com/aws/aws-sdk-go-v2/service/sqs"\n'
        "func f() { c.SendMessage(ctx, &sqs.SendMessageInput{}) }\n"
    )
    result = sc.scan([tmp_path], KNOWN)
    assert result.files == 7
    assert result.root == tmp_path.resolve()
    by = result.by_file
    assert where(by["app.py"]) == {"sqs": [("app.py", 3, "python")]}
    assert ("send_message", "app.py", 4, "python") in calls(by["app.py"])
    assert where(by["web.mjs"]) == {"sqs": [("web.mjs", 1, "node")], "dynamodb": [("web.mjs", 2, "node")]}
    assert calls(by["web.mjs"]) == [
        ("PutItem", "web.mjs", 3, "node"),  # the lib-dynamodb command, named as the real operation
        ("GetItem", "web.mjs", 4, "node"),
        ("SendMessage", "web.mjs", 5, "node"),
    ]
    old = by["old.js"]
    assert where(old) == {"s3": [("old.js", 2, "node")], "dynamodb": [("old.js", 3, "node")]}
    names = [c for c in calls(old) if c[0] in {"getObject", "PutItem", "BatchWriteItem", "nothing", "put"}]
    assert names == [
        ("getObject", "old.js", 4, "node"),
        ("PutItem", "old.js", 5, "node"),
        ("BatchWriteItem", "old.js", 6, "node"),
        ("nothing", "old.js", 7, "node"),
    ]
    assert where(by["clients.js"]) == {"sqs": [("clients.js", 1, "node")]}
    assert "plain.js" not in by or not by["plain.js"].services  # no client in sight
    assert where(by["App.java"]) == {"sqs": [("App.java", 2, "java")]}
    assert ("SendMessage", "App.java", 3, "java") in calls(by["App.java"])
    assert where(by["main.go"]) == {"sqs": [("main.go", 2, "go")]}
    assert ("SendMessage", "main.go", 3, "go") in calls(by["main.go"])
    assert result.code_services() == {"sqs", "dynamodb", "s3"}
    assert result.code_services("go") == {"sqs"}
    assert result.code_services("python") == {"sqs"}


def test_scan_says_where_each_resource_is(tmp_path):
    (tmp_path / "main.tf").write_text(
        'provider "aws" {}\nresource "aws_sqs_queue" "q" {}\n  data "aws_lambda_function" "f" {}\n'
        'resource "aws_region" "x" {}\nresource "aws_cloudwatch_log_group" "g" {}\n'
    )
    (tmp_path / "t.yaml").write_text(
        "AWSTemplateFormatVersion: x\nResources:\n  Q:\n    Type: AWS::SQS::Queue\n"
        "  F:\n    Type: AWS::Serverless::Function\n  O:\n    Type: AWS::Serverless::Mystery\n"
        "  I:\n    Type: AWS::Cognito::IdentityPool\n  L:\n    Type: AWS::ElasticLoadBalancingV2::LoadBalancer\n"
    )
    (tmp_path / "no-resources.json").write_text('{"Type": "AWS::SQS::Queue"}')
    (tmp_path / "cdk1.ts").write_text("import * as sqs from 'aws-cdk-lib/aws-sqs';\n")
    (tmp_path / "cdk2.ts").write_text("// x\nimport * as sns from '@aws-cdk/aws-sns';\n")
    (tmp_path / "cdk3.py").write_text("from aws_cdk import aws_s3 as s3\nfrom aws_cdk import aws_stepfunctions_tasks\n")
    (tmp_path / "cdk4.ts").write_text("import 'aws-cdk-lib/aws-elasticloadbalancingv2';\n")
    result = sc.scan([tmp_path], KNOWN)
    resources = {
        file: [(svc, rtype, loc.file, loc.line, loc.source) for svc, rtype, loc in usage.resources]
        for file, usage in result.by_file.items()
    }
    assert resources["main.tf"] == [
        ("sqs", "aws_sqs_queue", "main.tf", 2, "terraform"),
        ("lambda", "aws_lambda_function", "main.tf", 3, "terraform"),
        ("logs", "aws_cloudwatch_log_group", "main.tf", 5, "terraform"),
    ]
    assert resources["t.yaml"] == [
        ("sqs", "AWS::SQS::Queue", "t.yaml", 4, "cloudformation"),
        ("lambda", "AWS::Serverless::Function", "t.yaml", 6, "cloudformation"),
        ("cognito-identity", "AWS::Cognito::IdentityPool", "t.yaml", 10, "cloudformation"),
        ("elbv2", "AWS::ElasticLoadBalancingV2::LoadBalancer", "t.yaml", 12, "cloudformation"),
    ]
    assert "no-resources.json" not in resources  # "AWS::" without a Resources section is not a template
    assert resources["cdk1.ts"] == [("sqs", "cdk:sqs", "cdk1.ts", 1, "cdk")]
    assert resources["cdk2.ts"] == [("sns", "cdk:sns", "cdk2.ts", 2, "cdk")]
    assert resources["cdk3.py"] == [
        ("s3", "cdk:s3", "cdk3.py", 1, "cdk"),
        ("stepfunctions", "cdk:stepfunctions_tasks", "cdk3.py", 2, "cdk"),
    ]
    assert resources["cdk4.ts"] == [("elbv2", "cdk:elasticloadbalancingv2", "cdk4.ts", 1, "cdk")]


def test_cdk_files_are_not_also_scanned_as_sdk_code(tmp_path):
    (tmp_path / "stack.ts").write_text(
        "import 'aws-cdk-lib/aws-sqs';\nimport '@aws-sdk/client-sqs';\nnew SendMessageCommand({});\n"
    )
    (tmp_path / "Stack.java").write_text(
        "// aws-cdk-lib/aws-sqs\nimport software.amazon.awssdk.services.sqs.SqsClient;\nSendMessageRequest r;\n"
    )
    (tmp_path / "stack.go").write_text(
        '// aws-cdk-lib/aws-sqs\nimport "github.com/aws/aws-sdk-go-v2/service/sqs"\nx.SendMessage(1)\n'
    )
    (tmp_path / "stack.py").write_text('import aws_cdk\nboto3.client("sqs")\nx.send_message()\n')
    result = sc.scan([tmp_path], KNOWN)
    for usage in result.by_file.values():
        assert usage.services == {} and usage.calls == []
        assert [r[1] for r in usage.resources] == ["cdk:sqs"]


def test_terraform_and_cloudformation_names():
    names = sc.Names(KNOWN | {"events"})
    assert sc._tf_service("cloudwatch_event_rule", names) == "events"
    assert sc._tf_service("cloudwatch_log_group", names) == "logs"
    assert sc._tf_service("cognito_identity_pool", names) == "cognito-identity"
    assert sc._tf_service("cognito_user_pool", names) == "cognito-idp"
    assert sc._tf_service("region", names) is None
    assert sc._tf_service("sqs_queue_policy", names) == "sqs"
    assert sc._tf_service("unheard_of_thing", names) is None
    assert sc._cfn_service("Serverless", "Mystery", names) is None
    assert sc._cfn_service("Serverless", "Function", names) == "lambda"
    assert sc._cfn_service("Cognito", "IdentityPool", names) == "cognito-identity"
    assert sc._cfn_service("Cognito", "UserPool", names) == "cognito-idp"
    assert sc._cfn_service("ElasticLoadBalancingV2", "X", names) == "elbv2"
    assert sc._cdk_service("elasticloadbalancingv2", names) == "elbv2"
    assert sc._cdk_service("stepfunctions-tasks", names) == "stepfunctions"
    assert sc.Names({"s3"}).resolve("cloudwatchlogs") is None


def test_scan_walks_folders_and_files(tmp_path, monkeypatch):
    src = tmp_path / "src"
    for folder in ("node_modules", "pkg.egg-info", "keep"):
        (src / folder).mkdir(parents=True)
        (src / folder / "a.py").write_text('boto3.client("sqs")\n')
    (src / "top.py").write_text('boto3.client("sns")\n')
    other = tmp_path / "other.py"
    other.write_text('boto3.client("s3")\n')
    monkeypatch.chdir(tmp_path)
    result = sc.scan([other, src], KNOWN)
    assert sorted(result.by_file) == ["other.py", "src/keep/a.py", "src/top.py"]  # relative to where you are
    assert result.files == 3
    assert result.root == tmp_path.resolve()
    result = sc.scan([src], KNOWN)
    assert sorted(result.by_file) == ["keep/a.py", "top.py"]
    assert result.root == src.resolve()
    assert sorted(sc.scan([other], KNOWN).by_file) == ["other.py"]


def test_scan_skips_what_it_cannot_or_should_not_read(tmp_path):
    code = 'boto3.client("sqs")\n'
    (tmp_path / "a_broken.py").symlink_to(tmp_path / "nowhere.py")
    # write_bytes: on Windows write_text turns \n into \r\n, one byte over the limit
    (tmp_path / "b_huge.py").write_bytes((code + "#" * (sc.MAX_BYTES - len(code) + 1)).encode())
    (tmp_path / "c_limit.py").write_bytes((code + "#" * (sc.MAX_BYTES - len(code))).encode())
    (tmp_path / "d_bytes.py").write_bytes(b'x = "\xff\xfe"\nboto3.client("sns")\n')
    (tmp_path / "e_other.txt").write_text(code)
    result = sc.scan([tmp_path], KNOWN)
    assert sorted(result.by_file) == ["c_limit.py", "d_bytes.py"]
    assert result.files == 2
    assert where(result.by_file["d_bytes.py"]) == {"sns": [("d_bytes.py", 2, "python")]}


def fake_get(responses, calls=None):
    def get(url, **kwargs):
        if calls is not None:
            calls.append((url, kwargs))
        answer = responses[url] if isinstance(responses, dict) else responses
        if isinstance(answer, Exception):
            raise answer
        return answer

    return get


def age(path, seconds):
    import os
    import time

    old = time.time() - seconds
    os.utime(path, (old, old))


def test_latest_suite_version_picks_the_newest_tag_and_caches_it(isolated_home, monkeypatch):
    url = f"https://api.github.com/repos/{chk.SUITE_REPO}/tags"
    tags = json.dumps([{"name": n} for n in ("v1.9.0", "v1.10.0", "v1.2.3-rc1", "latest", "v0.9.9")]).encode()
    calls = []
    monkeypatch.setattr(fid, "_get", fake_get({url: tags}, calls))
    assert chk.latest_suite_version() == "v1.10.0"
    assert [c[0] for c in calls] == [url]
    cache = fid.cache_dir() / "suite-tags.json"
    assert json.loads(cache.read_text(encoding="utf-8")) == {"latest": "v1.10.0"}
    assert chk.latest_suite_version() == "v1.10.0" and len(calls) == 1  # cached
    age(cache, chk.MAIN_MAX_AGE - 60)
    assert chk.latest_suite_version() == "v1.10.0" and len(calls) == 1
    age(cache, chk.MAIN_MAX_AGE + 60)
    assert chk.latest_suite_version() == "v1.10.0" and len(calls) == 2  # a day later: asked again


def test_latest_suite_version_without_tags_or_network(isolated_home, monkeypatch):
    monkeypatch.setattr(fid, "_get", fake_get(fid.FidelityError("offline")))
    assert chk.latest_suite_version() is None
    assert not (fid.cache_dir() / "suite-tags.json").exists()
    monkeypatch.setattr(fid, "_get", fake_get(b"not json"))
    assert chk.latest_suite_version() is None
    monkeypatch.setattr(fid, "_get", fake_get(b'[{"name": "nightly"}]'))
    assert chk.latest_suite_version() is None
    assert json.loads((fid.cache_dir() / "suite-tags.json").read_text()) == {"latest": None}


ROWS = b'{"check_id": "a.one", "operations": ["a:X"]}\n\n{"fixture_id": "f"}\n{"check_id": "b.two", "operations": []}\n'


def test_parse_manifest_skips_blank_lines_and_wire_fixtures():
    assert [r["check_id"] for r in chk.parse_manifest(ROWS)] == ["a.one", "b.two"]
    with pytest.raises(fid.FidelityError, match=r"manifest.jsonl line 3 isn't JSON"):
        chk.parse_manifest(b'{"check_id": "a", "operations": []}\n\nnope\n')
    with pytest.raises(fid.FidelityError, match=r"line 2 has no check_id/operations"):
        chk.parse_manifest(b'{"check_id": "a", "operations": []}\n{"check_id": "b"}\n')
    assert chk.parse_manifest('{"check_id": "é", "operations": []}'.encode())[0]["check_id"] == "é"


def test_read_manifest_file_plain_or_gzip(tmp_path):
    plain = tmp_path / "manifest.jsonl"
    plain.write_bytes(ROWS)
    packed = tmp_path / "manifest.jsonl.gz"
    packed.write_bytes(gzip.compress(ROWS))
    assert chk.read_manifest_file(plain) == chk.read_manifest_file(packed) == chk.parse_manifest(ROWS)
    upper = tmp_path / "manifest.GZ"
    upper.write_bytes(ROWS)
    assert len(chk.read_manifest_file(upper)) == 2  # only ".gz" means compressed


def test_load_manifest_downloads_once_and_keeps_a_copy(isolated_home, monkeypatch):
    fid.cache_dir().mkdir(parents=True)  # already there
    calls = []
    url = f"{chk.RAW}/v1.0.1/manifest.jsonl"
    monkeypatch.setattr(fid, "_get", fake_get({url: ROWS}, calls))
    assert len(chk.load_manifest("v1.0.1")) == 2
    assert calls == [(url, {"accept": "text/plain", "gzip_ok": True})]
    cached = chk.manifest_path("v1.0.1")
    assert gzip.decompress(cached.read_bytes()) == ROWS
    assert not cached.with_suffix(".tmp").exists()
    assert len(chk.load_manifest("v1.0.1")) == 2 and len(calls) == 1
    age(cached, 10 * chk.MAIN_MAX_AGE)
    assert len(chk.load_manifest("v1.0.1")) == 2 and len(calls) == 1  # a tag never changes
    chk.load_manifest("v1.0.1", refresh=True)
    assert len(calls) == 2


def test_load_manifest_main_goes_stale(isolated_home, monkeypatch):
    calls = []
    url = f"{chk.RAW}/main/manifest.jsonl"
    monkeypatch.setattr(fid, "_get", fake_get({url: ROWS}, calls))
    chk.load_manifest()
    chk.load_manifest()
    assert len(calls) == 1
    age(chk.manifest_path("main"), chk.MAIN_MAX_AGE + 60)
    chk.load_manifest()
    assert len(calls) == 2


def test_load_manifest_offline_and_missing(isolated_home, monkeypatch):
    monkeypatch.setattr(fid, "_get", fake_get(fid.FidelityError("version v9 not found")))
    with pytest.raises(fid.FidelityError, match=f"no manifest.jsonl at 'v9' in {chk.SUITE_REPO}"):
        chk.load_manifest("v9")
    monkeypatch.setattr(fid, "_get", fake_get(fid.FidelityError("rate limited")))
    with pytest.raises(fid.FidelityError, match="rate limited"):
        chk.load_manifest("v9")
    path = chk.manifest_path("v9")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(ROWS))
    assert len(chk.load_manifest("v9", refresh=True)) == 2  # offline: the old copy beats nothing
    assert chk.manifest_path("a/b").name == "manifest-a_b.jsonl.gz"


def small_index():
    scores = {
        "units": [
            wire("w1", "fail", S3, "PutObject", "GetObject", failed="GetObject"),
            wire("w2", "pass", S3, "PutObject"),
            behavioral("b1", "pass", SQS),
            {"unitId": "skip", "kind": "wire", "outcome": "skipped", "services": [SQS]},
            {"outcome": "pass", "services": [SQS]},
        ]
    }
    manifest = [
        {"check_id": "b1", "service": "sqs__sns", "path": "p/b1.py", "operations": ["sqs:SendMessage"]},
        {"check_id": "unused", "service": "lambda", "operations": ["lambda:Invoke", "events:PutRule"]},
    ]
    return chk.Index(scores, manifest)


def test_index_reads_what_the_manifest_and_scores_say():
    index = small_index()
    assert index.known_services == {"sqs", "sns", "lambda", "events", "s3"}
    tests = {t.id: t for t in index.tests}
    assert set(tests) == {"w1", "w2", "b1", ""}
    assert tests["b1"].labels == [] and tests["b1"].path == "p/b1.py" and tests["b1"].group == "sqs__sns"
    assert tests["b1"].kind == "behavioral" and tests["b1"].services == {"sqs"}
    assert tests["b1"].ops == {"sqs:SendMessage"}
    assert tests[""].kind == "" and tests[""].ops == set() and tests[""].labels == []
    assert tests["w1"].ops == {"s3:PutObject", "s3:GetObject"} and tests["w1"].failed_at == "s3:GetObject"
    assert tests["w2"].failed_at is None and tests["w2"].path is None and tests["w2"].group is None
    assert index.ops_by_service["s3"] == {"putobject": "s3:PutObject", "getobject": "s3:GetObject"}
    assert [t.id for t in index.by_op["s3:PutObject"]] == ["w1", "w2"]
    assert index.names.resolve("sns") == "sns"  # known only from the manifest's service names
    assert index.resolve_call("put_object", {"s3", "sqs", "nope"}) == ["s3:PutObject"]
    assert index.resolve_call("put_object", {"sqs"}) == []
    assert index.resolve_call("send_message", {"sqs", "s3"}) == ["sqs:SendMessage"]


def test_index_labels_come_from_the_manifest():
    scores = {"units": [behavioral("b1", "pass", SQS)]}
    index = chk.Index(scores, [{"check_id": "b1", "labels": ["plane:data"], "operations": ["sqs:X"]}])
    assert index.tests[0].labels == ["plane:data"]


class FakeIssue:
    def __init__(self, title, severity, state="open", url="u"):
        self.title, self.severity = title, severity
        self.file = type("F", (), {"state": state, "url": url})()


def test_a_difference_as_json(project):
    index = chk.Index(SCORES, MANIFEST)
    test = next(t for t in index.tests if t.id == "ddb-tx-1")
    diff = chk.Difference(test, True, False, issues=[FakeIssue("T", "high"), FakeIssue("U", "", "fixed", "v")])
    out = diff.as_dict("v1.0.1")
    assert out["test"] == "ddb-tx-1" and out["kind"] == "wire"
    assert (out["operation"], out["mismatch"], out["step"]) == ("TransactWriteItems", "status", "2/2")
    assert (out["expected"], out["actual"]) == ("400 ValidationException", "200")
    assert out["at_operation"] is True and out["matches_usage"] is False
    assert out["issues"] == [
        {"title": "T", "severity": "high", "state": "open", "url": "u"},
        {"title": "U", "severity": None, "state": "fixed", "url": "v"},
    ]
    bare = chk.Difference(chk.Test("t", "fail", "behavioral", {"s3"}, set()), False, False).out("main")
    assert (bare.operation, bare.mismatch, bare.expected, bare.actual, bare.step, bare.url) == (None,) * 6


def test_a_difference_links_to_its_test_file():
    test = chk.Test("t", "fail", "behavioral", {"s3"}, set(), path="behavioral/s3/x.py")
    assert chk.Difference(test, False, False).out("v1").url == f"{chk.SUITE_URL}/blob/v1/behavioral/s3/x.py"


def used_by(*files_calls):
    result = sc.ScanResult(root=chk.Path("."))
    for file, services, calls_ in files_calls:
        usage = sc.Usage()
        for svc, source in services:
            usage.services.setdefault(svc, []).append(sc.Location(file, 1, source))
        for name, source, line in calls_:
            usage.calls.append((name, sc.Location(file, line, source)))
        result.by_file[file] = usage
    return result


def test_find_operations_uses_the_clients_of_the_file_or_of_the_language():
    result = used_by(
        ("a.py", [("s3", "python")], [("put_object", "python", 1), ("put_object", "python", 2)]),
        ("b.py", [], [("send_message", "python", 1)]),  # client made elsewhere: but no Python SQS client
        ("c.js", [], [("sendMessage", "node", 1)]),  # client made elsewhere: the project's Node services
        ("d.go", [("sqs", "go")], [("SendMessage", "go", 1)]),
        ("e.ts", [("sqs", "node")], [("SendMessage", "node", 1)]),
        ("f.java", [("sqs", "java")], [("PutObject", "java", 1)]),
    )
    index = chk.Index(
        {"units": [wire("w", "pass", S3, "PutObject"), wire("q", "pass", SQS, "SendMessage")]},
        [],
    )
    used = chk.find_operations(result, index)
    assert {op: [(loc.file, loc.line) for loc in locs] for op, locs in used.items()} == {
        "s3:PutObject": [("a.py", 1)],  # twice in a.py: one location per file
        "sqs:SendMessage": [("c.js", 1), ("d.go", 1), ("e.ts", 1)],
    }


def test_scan_from_calls_makes_one_file_per_service():
    index = chk.Index({"units": [wire("w", "pass", S3, "PutObject"), wire("q", "pass", SQS, "SendMessage")]}, [])
    calls = [
        {"service": "s3", "operation": "PutObject", "id": 4},
        {"service": "s3", "operation": "PutObject", "id": 5},
        {"service": "", "operation": "X"},
        {"service": "sqs", "operation": ""},
        {"service": "sqs", "operation": "SendMessage", "id": 6},
        {"service": "sqs", "operation": "Weird"},
        {"service": "mystery", "operation": "Do"},
    ]
    result, unknown = chk.scan_from_calls(calls, index, "calls.jsonl")
    assert result.files == 7 and result.sources == {chk.CALLS_SOURCE}
    assert sorted(result.by_file) == ["calls.jsonl (mystery)", "calls.jsonl (s3)", "calls.jsonl (sqs)"]
    s3 = result.by_file["calls.jsonl (s3)"]
    assert [(n, loc.line) for n, loc in s3.calls] == [("PutObject", 4)]  # once per operation
    assert [loc.line for loc in s3.services["s3"]] == [4, 5]
    assert (s3.calls[0][1].file, s3.calls[0][1].source) == ("calls.jsonl", chk.CALLS_SOURCE)
    assert [n for n, _ in result.by_file["calls.jsonl (sqs)"].calls] == ["SendMessage", "Weird"]
    assert unknown == ["mystery:Do", "sqs:Weird"]
    assert chk.scan_from_calls([], index)[0].sources == set()
    assert chk.scan_from_calls([{"service": "sqs"}], index)[0].by_file == {}


def test_analyze_orders_and_counts():
    index = chk.Index(SCORES, MANIFEST)
    result = used_by(
        ("a.py", [("dynamodb", "python")], [("transact_write_items", "python", 1), ("get_item", "python", 2)]),
        (
            "b.py",
            [("dynamodb", "python")],
            [("get_item", "python", 3), ("scan", "python", 4), ("list_tables", "python", 5)],
        ),
        ("c.py", [("s3", "python")], [("put_object", "python", 6)]),
    )
    report = chk.analyze(result, index, "v1", "v2")
    assert [o.operation for o in report.operations] == [
        "dynamodb:TransactWriteItems",
        "dynamodb:GetItem",
        "dynamodb:Scan",
        "s3:PutObject",
    ]
    tx = report.operations[0]
    assert [(d.test.id, d.at_operation, d.matches_usage) for d in tx.differences] == [
        ("ddb-tx-1", True, False),
        ("dynamodb.orders-flow", False, True),
    ]
    assert (tx.tests, tx.passed, tx.other_failing) == (3, 1, 0)
    get = report.operations[1]
    assert [d.test.id for d in get.differences] == ["dynamodb.orders-flow"]
    assert get.other_failing == 2  # ddb-get-1 (fails at CreateTable) and big-flow (calls more than used)
    ddb = next(s for s in report.services if s.service == "dynamodb")
    assert (ddb.tests, ddb.passed) == (5, 1)
    assert ddb.sources == ["python"]
    assert [s.service for s in report.services] == ["dynamodb", "s3"]
    assert report.uncovered == [] and report.sources == [] and report.files == 0


def test_analyze_sorts_exact_failures_before_look_alikes():
    scores = {
        "units": [
            wire("z-at", "fail", S3, "PutObject", "GetObject", failed="PutObject"),
            behavioral("m-flow", "fail", S3),
            behavioral("a-flow", "fail", S3),
        ]
    }
    manifest = [
        {"check_id": "m-flow", "operations": ["s3:PutObject"]},
        {"check_id": "a-flow", "operations": ["s3:PutObject", "s3:Missing"]},
    ]
    index = chk.Index(scores, manifest)
    result = used_by(("a.py", [("s3", "python")], [("put_object", "python", 1)]))
    report = chk.analyze(result, index, "v1", "v2")
    diffs = report.operations[0].differences
    assert [(d.test.id, d.at_operation, d.matches_usage) for d in diffs] == [
        ("z-at", True, False),
        ("m-flow", False, True),
    ]
    assert report.operations[0].other_failing == 1
    assert report.uncovered == []
    assert (
        chk.analyze(used_by(("x.py", [("s3", "python")], [("nothing_known", "python", 1)])), index, "v", "s").uncovered
        == []
    )


def test_analyze_reports_infrastructure_and_cloudformation():
    index = chk.Index(SCORES, MANIFEST)
    result = used_by(("a.py", [], []))
    result.by_file["t.yaml"] = sc.Usage(
        resources=[
            ("dynamodb", "AWS::DynamoDB::Table", sc.Location("t.yaml", 3, "cloudformation")),
        ]
    )
    result.by_file["m.tf"] = sc.Usage(resources=[("sqs", "aws_sqs_queue", sc.Location("m.tf", 1, "terraform"))])
    report = chk.analyze(result, index, "v1", "v2")
    by = {s.service: s for s in report.services}
    assert (by["dynamodb"].cfn_tests, by["dynamodb"].cfn_passed) == (2, 1)
    assert [t.id for t in by["dynamodb"].cfn_failing] == ["cloudformation__dynamodb.cfn-table"]
    assert by["dynamodb"].sources == ["cloudformation"]
    assert (by["sqs"].cfn_tests, by["sqs"].cfn_passed, by["sqs"].cfn_failing) == (0, 0, [])
    assert by["sqs"].sources == ["terraform"]
    out = report.as_dict(limit=1)
    cfn = next(s for s in out["services"] if s["service"] == "dynamodb")["cloudformation"]
    assert cfn == {"tests": 2, "passed": 1, "failing": ["cloudformation__dynamodb.cfn-table"]}
    assert next(s for s in out["services"] if s["service"] == "sqs")["cloudformation"] is None


def test_attach_issues_and_fixes(monkeypatch):
    from awsemu import issues as iss

    index = chk.Index(SCORES, MANIFEST)
    result = used_by(
        ("a.py", [("dynamodb", "python")], [("transact_write_items", "python", 1), ("get_item", "python", 2)])
    )
    report = chk.analyze(result, index, "v1", "v2")
    seen = []
    issue = FakeIssue("T", "high")
    issue.tests = {"ddb-tx-1"}
    monkeypatch.setattr(
        iss, "for_services", lambda services, refresh=False: seen.append((services, refresh)) or [issue]
    )
    monkeypatch.setattr(iss, "by_test", lambda found: {t: [i] for i in found for t in i.tests})
    chk.attach_issues(report, refresh=True)
    assert seen == [({"dynamodb"}, True)]
    assert report.issues_checked is True
    ids = {d.test.id: d.issues for d in report.operations[0].differences}
    assert ids["ddb-tx-1"] == [issue] and ids["dynamodb.orders-flow"] == []
    chk.attach_issues(report)
    assert seen[-1][1] is False
    empty = chk.analyze(used_by(("a.py", [], [])), index, "v1", "v2")
    seen.clear()
    chk.attach_issues(empty)
    assert empty.issues_checked is True and seen == []
    chk.attach_fixes(report, "v1", {"units": [{"unitId": "ddb-tx-1", "outcome": "pass"}]})
    assert report.latest is None  # nothing newer
    chk.attach_fixes(report, "v2", {"units": [{"unitId": "ddb-tx-1", "outcome": "pass"}, {"unitId": "x"}]})
    assert report.latest == "v2"
    assert {d.test.id: d.fixed_in for d in report.operations[0].differences} == {
        "ddb-tx-1": "v2",
        "dynamodb.orders-flow": None,
    }
    summary = report.as_dict()["summary"]
    assert (summary["explained_by_issues"], summary["fixed_in_latest"], summary["latest"]) == (1, 1, "v2")
    assert summary["operations"] == 2 and summary["differences"] == 2


def test_load_index_picks_the_suite_and_the_manifest(monkeypatch, tmp_path):
    monkeypatch.setattr(fid, "pick_release", lambda release, refresh: ("v1", SCORES, "0.1"))
    monkeypatch.setattr(fid, "suite_version", lambda tag: None)
    monkeypatch.setattr(chk, "latest_suite_version", lambda: None)
    loaded = []
    monkeypatch.setattr(chk, "load_manifest", lambda ref, refresh=False: loaded.append((ref, refresh)) or MANIFEST)
    tag, suite, index, installed = chk.load_index("v1", refresh=True)
    assert (tag, suite, installed) == ("v1", "main", "0.1") and loaded == [("main", True)]
    assert index.known_services
    monkeypatch.setattr(chk, "latest_suite_version", lambda: "v7.0.0")
    assert chk.load_index("v1")[1] == "v7.0.0"
    assert chk.load_index("v1", manifest_ref="v3")[1] == "v3"
    monkeypatch.setattr(fid, "suite_version", lambda tag: "v1.0.2")
    assert chk.load_index("v1")[1] == "v1.0.2"
    path = tmp_path / "mine.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in MANIFEST))
    assert chk.load_index("v1", manifest_ref=str(path))[1] == "mine.jsonl"
    monkeypatch.setattr(
        chk, "load_manifest", lambda ref, refresh=False: (_ for _ in ()).throw(fid.FidelityError("down"))
    )
    with pytest.raises(chk.errors.RuntimeErrorWithHint, match="down") as caught:
        chk.load_index("v1")
    assert (
        caught.value.hint
        == "Check your connection, or pass --manifest FILE (manifest.jsonl from a clone of the tests repository)."
    )


def test_scan_lib_dynamodb_alone_makes_doc_client_calls(tmp_path):
    (tmp_path / "lib.mjs").write_text(
        'import {PutCommand} from "@aws-sdk/lib-dynamodb";\nnew PutCommand({});\nnew SendMessageCommand({});\n'
    )
    result = sc.scan([tmp_path], KNOWN)
    assert calls(result.by_file["lib.mjs"]) == [
        ("PutItem", "lib.mjs", 2, "node"),
        ("SendMessage", "lib.mjs", 3, "node"),
    ]


def test_scan_paths_outside_the_folder_you_are_in_stay_whole(tmp_path, monkeypatch):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    here = tmp_path / "here"
    here.mkdir()
    (elsewhere / "a.py").write_text('boto3.client("sqs")\n')
    (here / "b.py").write_text('boto3.client("sqs")\n')
    monkeypatch.chdir(here)
    result = sc.scan([elsewhere / "a.py", here / "b.py"], KNOWN)
    assert sorted(result.by_file) == [(elsewhere / "a.py").as_posix(), "b.py"]


def test_terraform_names_made_of_several_words():
    names = sc.Names(KNOWN)
    assert sc._tf_service("step_functions_thing", names) == "stepfunctions"


def test_analyze_cloudformation_counts_and_cdk_sources():
    scores = {
        "units": [
            behavioral("cloudformation__sqs.b", "fail", CFN, SQS),
            behavioral("cloudformation__sqs.a", "fail", CFN, SQS),
            behavioral("cloudformation__sqs.c", "pass", CFN, SQS),
            behavioral("cloudformation__sqs.d", "pass", CFN, SQS),
            behavioral("cloudformation__sqs.e", "pass", CFN, SQS),
            behavioral("sqs.plain", "pass", SQS),
        ]
    }
    manifest = [
        {"check_id": f"cloudformation__sqs.{n}", "service": "cloudformation__sqs", "operations": ["sqs:X"]}
        for n in "abcde"
    ]
    index = chk.Index(scores, manifest)
    result = sc.ScanResult(root=chk.Path("."))
    result.by_file["stack.py"] = sc.Usage(resources=[("sqs", "cdk:sqs", sc.Location("stack.py", 1, "cdk"))])
    (sqs,) = chk.analyze(result, index, "v1", "v2").services
    assert (sqs.cfn_tests, sqs.cfn_passed) == (5, 3)
    assert [t.id for t in sqs.cfn_failing] == ["cloudformation__sqs.a", "cloudformation__sqs.b"]
    assert sqs.sources == ["cdk"]


def test_analyze_puts_calls_that_match_the_whole_usage_first():
    scores = {
        "units": [
            wire("a-near", "fail", S3, "PutObject", "GetObject", failed="PutObject"),
            wire("b-far", "fail", S3, "PutObject", "Other", failed="PutObject"),
            wire("c-near", "fail", S3, "PutObject", "GetObject", failed="PutObject"),
        ]
    }
    result = used_by(("a.py", [("s3", "python")], [("put_object", "python", 1), ("get_object", "python", 2)]))
    report = chk.analyze(result, chk.Index(scores, []), "v1", "v2")
    differences = next(o for o in report.operations if o.operation == "s3:PutObject").differences
    assert [(d.test.id, d.matches_usage) for d in differences] == [("a-near", True), ("c-near", True), ("b-far", False)]


def test_find_operations_for_clients_made_elsewhere_in_each_language():
    index = chk.Index({"units": [wire("q", "pass", SQS, "SendMessage")]}, [])
    result = used_by(
        ("a.java", [("sqs", "java")], []),
        ("b.java", [], [("sendMessage", "java", 1)]),
        ("a.go", [("sqs", "go")], []),
        ("b.go", [], [("SendMessage", "go", 1)]),
        ("a.js", [("sqs", "node")], []),
        ("b.js", [], [("sendMessage", "node", 1)]),
        ("a.py", [("sqs", "python")], []),
        ("b.py", [], [("send_message", "python", 1)]),
    )
    used = chk.find_operations(result, index)
    assert [(loc.file) for loc in used["sqs:SendMessage"]] == ["b.java", "b.go", "b.js", "b.py"]


def test_index_copes_with_thin_scores():
    assert chk.Index({}, []).tests == []
    index = chk.Index({"units": [{"unitId": "u", "outcome": "pass"}]}, [])
    assert index.tests[0].services == set()
    only_operation = {
        "unitId": "w",
        "kind": "wire",
        "outcome": "fail",
        "services": [S3],
        "detail": {"operation": "PutObject"},
    }
    (test,) = chk.Index({"units": [only_operation]}, []).tests
    assert test.ops == {"s3:PutObject"} and test.failed_at == "s3:PutObject"


def test_attach_fixes_without_units():
    report = chk.analyze(used_by(("a.py", [], [])), chk.Index(SCORES, MANIFEST), "v1", "v2")
    chk.attach_fixes(report, "v2", {})
    assert report.latest == "v2"


def test_load_index_passes_the_release_and_refresh_on(monkeypatch):
    picked = []
    monkeypatch.setattr(
        fid, "pick_release", lambda release, refresh: picked.append((release, refresh)) or ("v1", SCORES, None)
    )
    monkeypatch.setattr(fid, "suite_version", lambda tag: None)
    monkeypatch.setattr(chk, "latest_suite_version", lambda: (_ for _ in ()).throw(AssertionError("asked")))
    monkeypatch.setattr(chk, "load_manifest", lambda ref, refresh=False: MANIFEST)
    chk.load_index("v1", manifest_ref="v3")
    chk.load_index("v2", manifest_ref="v3", refresh=True)
    assert picked == [("v1", False), ("v2", True)]


def test_differences_and_calls_keep_what_they_were_given():
    test = chk.Test("t", "fail", "behavioral", {"s3"}, set(), path="behavioral/s3/x.py")
    assert chk.Difference(test, False, False).as_dict("v1")["url"] == f"{chk.SUITE_URL}/blob/v1/behavioral/s3/x.py"
    index = chk.Index({"units": [wire("q", "pass", SQS, "SendMessage")]}, [])
    result, _ = chk.scan_from_calls([{"service": "sqs", "operation": "SendMessage"}], index)
    assert result.by_file["calls.jsonl (sqs)"].calls[0][1].line == 0


def test_check_says_what_doesnt_work_in_the_services_awsemu_only_lists(runner, cached, tmp_path):
    rds = "com.amazonaws.rds#AmazonRDSv19"
    ecache = "com.amazonaws.elasticache#AmazonElastiCacheV9"
    scores = {
        **SCORES,
        "units": [behavioral("rds.create", "pass", rds), behavioral("elasticache.list", "pass", ecache)],
    }
    manifest = [
        {"check_id": "rds.create", "service": "rds", "labels": [], "path": "p", "operations": ["rds:CreateDBInstance"]},
        {
            "check_id": "elasticache.list",
            "service": "elasticache",
            "labels": [],
            "path": "p",
            "operations": ["elasticache:DescribeCacheClusters"],
        },
    ]
    d = fid.cache_dir()
    (d / "v1.0.385.json.gz").write_bytes(gzip.compress(json.dumps(scores).encode()))
    (d / "manifest-v1.0.0.jsonl.gz").write_bytes(gzip.compress("\n".join(json.dumps(r) for r in manifest).encode()))
    proj = tmp_path / "db"
    proj.mkdir()
    (proj / "app.py").write_text(
        "import boto3\n"
        'boto3.client("rds").create_db_instance()\n'
        'boto3.client("elasticache").describe_cache_clusters()\n'
    )

    result = runner.invoke(cli, ["check", str(proj), "--no-explain"])
    assert result.exit_code == 0, result.output
    assert "real MySQL or PostgreSQL" in result.output and "memcached clusters are records only" in result.output
    data = json.loads(runner.invoke(cli, ["check", str(proj), "--json", "--no-explain"]).output)
    validate("check", data)
    assert {s["service"]: s.get("note") for s in data["services"]} == {
        "rds": chk.NOTES["rds"],
        "elasticache": chk.NOTES["elasticache"],
    }
    assert all("1.0.961" in n for k, n in chk.NOTES.items() if k != "bedrock-runtime")
    assert "canned responses" in chk.NOTES["bedrock-runtime"] and "1.0.1031" in chk.NOTES["bedrock-runtime"]
