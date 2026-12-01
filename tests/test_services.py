"""Service commands with a fake boto3 client (no network, no boto3 needed)."""

import json
from datetime import datetime


from awsemu.cli import cli
from awsemu.commands import dynamodb, s3, sqs


class FakePaginator:
    def __init__(self, pages):
        self.pages = pages
        self.kwargs = None

    def paginate(self, **kwargs):
        self.kwargs = kwargs
        pages = self.pages(**kwargs) if callable(self.pages) else self.pages
        return iter([pages] if isinstance(pages, dict) else pages)


class FakeClient:
    def __init__(self, **responses):
        self.responses = responses
        self.calls = []

    def get_paginator(self, op):
        return FakePaginator(self.responses[op])

    def __getattr__(self, op):
        def call(**kwargs):
            self.calls.append((op, kwargs))
            value = self.responses.get(op, {})
            return value(**kwargs) if callable(value) else value

        return call


def patch_client(monkeypatch, module, fake):
    monkeypatch.setattr(module, "client", lambda service, port: fake)


def test_s3_ls_buckets(runner, monkeypatch, running):
    fake = FakeClient(list_buckets={"Buckets": [{"Name": "photos", "CreationDate": datetime(2026, 11, 15, 9, 0)}]})
    patch_client(monkeypatch, s3, fake)
    result = runner.invoke(cli, ["s3", "ls"])
    assert result.exit_code == 0, result.output
    assert "photos" in result.output and "2026-11-15 09:00:00" in result.output


def test_s3_ls_objects(runner, monkeypatch, running):
    fake = FakeClient(
        list_objects_v2=[
            {
                "CommonPrefixes": [{"Prefix": "2026/"}],
                "Contents": [{"Key": "a.txt", "Size": 2048, "LastModified": datetime(2026, 1, 1)}],
            }
        ]
    )
    patch_client(monkeypatch, s3, fake)
    result = runner.invoke(cli, ["s3", "ls", "s3://photos/"])
    assert result.exit_code == 0, result.output
    assert "2026/" in result.output and "a.txt" in result.output and "2.0 KiB" in result.output


def test_s3_mb(runner, monkeypatch, running):
    fake = FakeClient()
    patch_client(monkeypatch, s3, fake)
    result = runner.invoke(cli, ["s3", "mb", "a", "s3://b"])
    assert result.exit_code == 0
    assert [c[1]["Bucket"] for c in fake.calls] == ["a", "b"]


def test_sqs_ls_and_send(runner, monkeypatch, running):
    url = "https://127.0.0.1:9297/000000000000/jobs"
    fake = FakeClient(
        list_queues={"QueueUrls": [url]},
        get_queue_attributes={
            "Attributes": {
                "ApproximateNumberOfMessages": "3",
                "ApproximateNumberOfMessagesNotVisible": "1",
                "ApproximateNumberOfMessagesDelayed": "0",
            }
        },
        get_queue_url={"QueueUrl": url},
        send_message={"MessageId": "m-1"},
    )
    patch_client(monkeypatch, sqs, fake)
    result = runner.invoke(cli, ["sqs", "ls"])
    assert result.exit_code == 0 and "jobs" in result.output and "3" in result.output
    result = runner.invoke(cli, ["sqs", "send", "jobs", '{"x":1}', "-a", "kind=test"])
    assert result.exit_code == 0, result.output
    op, kwargs = fake.calls[-1]
    assert op == "send_message" and kwargs["QueueUrl"] == url
    assert kwargs["MessageAttributes"]["kind"]["StringValue"] == "test"


def test_dynamodb_put_and_scan(runner, monkeypatch, running):
    fake = FakeClient(
        scan=[{"Items": [{"id": {"S": "u1"}, "age": {"N": "30"}}]}],
        describe_table={"Table": {"KeySchema": [{"AttributeName": "id", "KeyType": "HASH"}]}},
    )
    patch_client(monkeypatch, dynamodb, fake)
    result = runner.invoke(cli, ["ddb", "put", "users", '{"id": "u2", "age": 41}'])
    assert result.exit_code == 0, result.output
    assert fake.calls[0][1]["Item"] == {"id": {"S": "u2"}, "age": {"N": "41"}}
    result = runner.invoke(cli, ["ddb", "scan", "users", "--json"])
    assert json.loads(result.output) == [{"id": "u1", "age": 30}]


def test_overview_survives_failing_service(runner, monkeypatch, running):
    class Boom(Exception):
        pass

    def fake_client(service, port):
        if service == "s3":
            return FakeClient(list_buckets={"Buckets": [{"Name": "b1"}]})
        if service == "sqs":

            def fail(**_):
                raise Boom("not implemented")

            return FakeClient(list_queues=fail)
        return FakeClient(
            list_tables={"TableNames": []},
            list_event_buses={"EventBuses": []},
            **{
                op: [{}]
                for op in (
                    "list_topics",
                    "list_functions",
                    "list_secrets",
                    "describe_parameters",
                    "list_streams",
                    "list_state_machines",
                    "describe_log_groups",
                    "list_roles",
                )
            },
        )

    monkeypatch.setattr("awsemu.clients.client", fake_client)
    result = runner.invoke(cli, ["overview"])
    assert result.exit_code == 0, result.output
    assert "S3 buckets" in result.output and "b1" in result.output
    assert "SQS queues" in result.output and "not implemented" in result.output
    assert "DynamoDB" not in result.output  # empty services hidden by default


def test_service_command_without_emulator(runner):
    result = runner.invoke(cli, ["s3", "ls"])
    assert result.exit_code == 1
    assert "awsemu start" in result.output


def test_client_errors_show_hint(runner, monkeypatch, running):
    class ClientError(Exception):  # same name as botocore's, which is what awsemu checks
        response = {"Error": {"Code": "AccessDenied", "Message": "Sign the request with the emulator credentials"}}

    def boom(**_):
        raise ClientError("denied")

    patch_client(monkeypatch, s3, FakeClient(list_buckets=boom))
    result = runner.invoke(cli, ["s3", "ls"])
    assert result.exit_code == 1
    assert "AccessDenied" in result.output and 'eval "$(awsemu env)"' in result.output


def test_generated_botocore_subclasses_are_handled(runner, monkeypatch, running):
    """botocore raises classes named after the code (seen against the real emulator)."""
    ClientError = type("ClientError", (Exception,), {"__module__": "botocore.exceptions"})
    NoSuchBucket = type("NoSuchBucket", (ClientError,), {"__module__": "botocore.errorfactory"})

    def boom(**_):
        exc = NoSuchBucket("nope")
        exc.response = {"Error": {"Code": "NoSuchBucket", "Message": "The bucket does not exist"}}
        raise exc

    patch_client(monkeypatch, s3, FakeClient(list_objects_v2=boom, get_object=boom))
    result = runner.invoke(cli, ["s3", "cat", "missing/key"])
    assert result.exit_code == 1
    assert "NoSuchBucket: The bucket does not exist" in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)


def test_listings_read_every_page(monkeypatch):
    from awsemu.services import s3 as s3svc, sqs as sqssvc

    fake = FakeClient(
        list_queues=[{"QueueUrls": ["https://x/1/a"], "NextToken": "t"}, {"QueueUrls": ["https://x/1/b"]}],
        list_buckets=[{"Buckets": [{"Name": "one"}], "ContinuationToken": "t"}, {"Buckets": [{"Name": "two"}]}],
    )
    paginators = []
    get = fake.get_paginator
    fake.get_paginator = lambda op: paginators.append(p := get(op)) or p
    assert sqssvc.queues(fake) == ["a", "b"]
    assert s3svc.buckets(fake) == ["one", "two"]
    assert [p.kwargs for p in paginators] == [{"PaginationConfig": {"PageSize": 1000}}] * 2
