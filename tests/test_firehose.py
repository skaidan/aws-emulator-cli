"""``awsemu firehose`` and the ``delivery_streams`` seed section, with a fake Firehose shaped like the emulator's."""

import json

import pytest
from botocore.exceptions import ClientError

from awsemu import cost, seed
from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.commands import firehose as cmd
from awsemu.errors import UsageError
from awsemu.seeding import Report
from awsemu.services import firehose as svc
from tests.test_services import FakeClient, patch_client

ROLE = "arn:aws:iam::000000000000:role/awsemu-firehose-role"


def stream(name="clicks", bucket="logs", prefix=None, seconds=300, mb=5, compression="UNCOMPRESSED", source=None):
    """A DescribeDeliveryStream answer (what the emulator returns for an ExtendedS3 destination)."""
    s3 = {
        "RoleARN": ROLE,
        "BucketARN": f"arn:aws:s3:::{bucket}",
        "BufferingHints": {"SizeInMBs": mb, "IntervalInSeconds": seconds},
        "CompressionFormat": compression,
        "EncryptionConfiguration": {"NoEncryptionConfig": "NoEncryption"},
        "CloudWatchLoggingOptions": {"Enabled": False},
    }
    if prefix is not None:
        s3["Prefix"] = prefix
    desc = {
        "DeliveryStreamName": name,
        "DeliveryStreamARN": f"arn:aws:firehose:us-east-1:000000000000:deliverystream/{name}",
        "DeliveryStreamStatus": "ACTIVE",
        "DeliveryStreamType": "KinesisStreamAsSource" if source else "DirectPut",
        "VersionId": "1",
        "Destinations": [
            {
                "DestinationId": "destinationId-000000000001",
                "S3DestinationDescription": s3,
                "ExtendedS3DestinationDescription": s3,
            }
        ],
        "HasMoreDestinations": False,
    }
    if source:
        desc["Source"] = {"KinesisStreamSourceDescription": {"KinesisStreamARN": source, "RoleARN": ROLE}}
    return desc


def redshift(name="warehouse"):
    desc = stream(name)
    desc["Destinations"] = [{"DestinationId": "destinationId-000000000001", "RedshiftDestinationDescription": {}}]
    return desc


class Firehose(FakeClient):
    """The delivery streams it has, by name; anything else is not found."""

    def __init__(self, found=(), page=100, **more):
        self.found = {d["DeliveryStreamName"]: d for d in found}

        def lst(**kw):
            names = sorted(self.found)
            start = (
                names.index(kw["ExclusiveStartDeliveryStreamName"]) + 1
                if "ExclusiveStartDeliveryStreamName" in kw
                else 0
            )
            return {
                "DeliveryStreamNames": names[start : start + page],
                "HasMoreDeliveryStreams": start + page < len(names),
            }

        def get(DeliveryStreamName):
            if DeliveryStreamName not in self.found:
                raise ClientError(
                    {
                        "Error": {
                            "Code": "ResourceNotFoundException",
                            "Message": "Firehose x under account 0 not found.",
                        }
                    },
                    "DescribeDeliveryStream",
                )
            desc = dict(self.found[DeliveryStreamName])
            self.found[DeliveryStreamName]["DeliveryStreamStatus"] = "ACTIVE"  # a stream settles after one look
            return {"DeliveryStreamDescription": desc}

        def put_batch(DeliveryStreamName, Records):
            return {
                "FailedPutCount": 0,
                "Encrypted": False,
                "RequestResponses": [{"RecordId": f"id{i}"} for i, _ in enumerate(Records)],
            }

        def create(**kw):
            self.found[kw["DeliveryStreamName"]] = {
                **stream(kw["DeliveryStreamName"]),
                "DeliveryStreamStatus": "CREATING",
            }
            return {"DeliveryStreamARN": "arn"}

        responses = {
            "list_delivery_streams": lst,
            "describe_delivery_stream": get,
            "put_record_batch": put_batch,
            "create_delivery_stream": create,
            "update_destination": lambda **kw: {},
        }
        super().__init__(**{**responses, **more})


def call(f, op):
    return [kw for name, kw in f.calls if name == op]


@pytest.fixture
def fh(monkeypatch, running):
    f = Firehose(
        [stream("clicks", "logs", "a/", source="arn:aws:kinesis:us-east-1:000000000000:stream/raw"), redshift()]
    )
    patch_client(monkeypatch, cmd, f)
    return f


# --------------------------------------------------------------------------- ls, describe


def test_ls_table_and_json(runner, fh):
    out = runner.invoke(cli, ["firehose", "ls"]).output
    assert "clicks" in out and "s3://logs/a/" in out and "stream/raw" in out and "redshift" in out and "direct" in out
    data = json.loads(runner.invoke(cli, ["firehose", "ls", "--json"]).output)
    assert data == [
        {
            "name": "clicks",
            "status": "ACTIVE",
            "source": "arn:aws:kinesis:us-east-1:000000000000:stream/raw",
            "destination": "s3://logs/a/",
        },
        {"name": "warehouse", "status": "ACTIVE", "source": "", "destination": "redshift"},
    ]


def test_ls_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, Firehose())
    assert "No delivery streams" in runner.invoke(cli, ["firehose", "ls"]).output


def test_names_follow_the_pages():
    f = Firehose([stream(n) for n in "abcde"], page=2)
    assert svc.names(f) == list("abcde")
    assert len(call(f, "list_delivery_streams")) == 3


def test_details_and_describe(monkeypatch):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: Firehose([stream()]))
    arn = "arn:aws:firehose:us-east-1:000000000000:deliverystream/clicks"
    assert svc.describe(parse_arn(arn), 9297, arn)["DeliveryStreamName"] == "clicks"
    with pytest.raises(UsageError):
        svc.describe(parse_arn("arn:aws:firehose:us-east-1:000000000000:other/x"), 9297, "x")


# --------------------------------------------------------------------------- put


def test_put_one_record(runner, fh):
    result = runner.invoke(cli, ["firehose", "put", "clicks", '{"page": "/"}'])
    assert result.exit_code == 0, result.output
    assert call(fh, "put_record_batch") == [{"DeliveryStreamName": "clicks", "Records": [{"Data": b'{"page": "/"}'}]}]
    assert "put 1 record(s) in clicks" in result.output


def test_put_a_file_is_one_record_per_line_in_batches_of_500(runner, fh, tmp_path):
    path = tmp_path / "lines.txt"
    path.write_bytes(
        b"".join(b"line %d\n" % i for i in range(1199)) + b"\n  \nlast"
    )  # blanks skipped, no final newline
    result = runner.invoke(cli, ["firehose", "put", "clicks", "--file", str(path), "--json"])
    assert result.exit_code == 0, result.output
    sent = call(fh, "put_record_batch")
    assert [len(kw["Records"]) for kw in sent] == [500, 500, 200]
    assert sent[0]["Records"][0] == {"Data": b"line 0\n"} and sent[2]["Records"][-1] == {"Data": b"last\n"}
    assert json.loads(result.output) == {"stream": "clicks", "sent": 1200, "failed": 0, "errors": []}


def test_put_reports_failed_records_and_exits_1(runner, monkeypatch, running):
    def put_batch(DeliveryStreamName, Records):
        return {
            "FailedPutCount": 1,
            "RequestResponses": [
                {"RecordId": "id0"},
                {"ErrorCode": "ServiceUnavailableException", "ErrorMessage": "Slow down."},
            ],
        }

    patch_client(monkeypatch, cmd, Firehose(put_record_batch=put_batch))
    result = runner.invoke(cli, ["firehose", "put", "clicks", "--file", "-"], input="a\nb\n")
    assert result.exit_code == 1
    assert (
        "1 of 2 record(s) failed" in result.output
        and "record 2: ServiceUnavailableException: Slow down." in result.output
    )
    result = runner.invoke(cli, ["firehose", "put", "clicks", "--file", "-", "--json"], input="a\nb\n")
    assert result.exit_code == 1
    assert json.loads(result.output) == {
        "stream": "clicks",
        "sent": 1,
        "failed": 1,
        "errors": ["record 2: ServiceUnavailableException: Slow down."],
    }


@pytest.mark.parametrize(
    "args, stdin, message",
    [
        (["clicks"], None, "give DATA or --file"),
        (["clicks", "x", "--file", "-"], "a\n", "not both"),
        (["clicks", "--file", "-"], "\n \n", "no records"),
    ],
)
def test_put_usage_errors(runner, fh, args, stdin, message):
    result = runner.invoke(cli, ["firehose", "put", *args], input=stdin)
    assert result.exit_code == 2 and message in result.output
    assert not call(fh, "put_record_batch")


# --------------------------------------------------------------------------- apply


@pytest.fixture
def apply_seed(monkeypatch, tmp_path):
    def run(text, f):
        iam = FakeClient(get_role={"Role": {"Arn": ROLE}})
        monkeypatch.setattr("awsemu.clients.client", lambda service, port: iam if service == "iam" else f)
        report = Report()
        svc.apply(seed.load_text(text, "seed.yaml", tmp_path), 9297, report)
        run.iam = iam
        return report.rows

    return run


def test_apply_creates_and_waits_for_active(apply_seed):
    text = (
        "delivery_streams:\n"
        "  - {name: plain, s3: {bucket: logs}}\n"
        "  - {name: tuned, s3: {bucket: logs, prefix: t/, buffer_seconds: 60, buffer_mb: 1, compression: GZIP}}\n"
        "  - {name: fed, source: {stream: raw}, s3: {bucket: logs}}\n"
    )
    f = Firehose()
    created = []
    make = f.responses["create_delivery_stream"]
    f.responses["create_delivery_stream"] = lambda **kw: (created.append(kw), make(**kw))[1]
    rows = apply_seed(text, f)
    assert [r[2] for r in rows] == ["created"] * 3 and rows[0][:2] == ["delivery stream", "plain"]
    assert created[0] == {
        "DeliveryStreamName": "plain",
        "ExtendedS3DestinationConfiguration": {
            "RoleARN": ROLE,
            "BucketARN": "arn:aws:s3:::logs",
            "Prefix": "",
            "BufferingHints": {"SizeInMBs": 5, "IntervalInSeconds": 300},
            "CompressionFormat": "UNCOMPRESSED",
        },
    }
    assert created[1]["ExtendedS3DestinationConfiguration"]["BufferingHints"] == {
        "SizeInMBs": 1,
        "IntervalInSeconds": 60,
    }
    assert created[1]["ExtendedS3DestinationConfiguration"]["CompressionFormat"] == "GZIP"
    assert created[2]["DeliveryStreamType"] == "KinesisStreamAsSource"
    assert created[2]["KinesisStreamSourceConfiguration"] == {
        "KinesisStreamARN": "arn:aws:kinesis:us-east-1:000000000000:stream/raw",
        "RoleARN": ROLE,
    }
    assert [kw["PolicyName"] for _, kw in apply_seed.iam.calls if _ == "put_role_policy"] == ["read-kinesis"]


def test_apply_leaves_what_matches_and_updates_what_differs(apply_seed):
    f = Firehose([stream("same", "logs", "a/", 60, 1, "GZIP"), stream("old", "logs")])
    text = (
        "delivery_streams:\n"
        "  - {name: same, s3: {bucket: logs, prefix: a/, buffer_seconds: 60, buffer_mb: 1, compression: GZIP}}\n"
        "  - {name: old, s3: {bucket: other, prefix: new/, compression: Snappy}}\n"
    )
    assert apply_seed(text, f) == [
        ["delivery stream", "same", "unchanged", ""],
        ["delivery stream", "old", "updated", ""],
    ]
    update = call(f, "update_destination")
    assert len(update) == 1 and update[0]["DeliveryStreamName"] == "old"
    assert update[0]["CurrentDeliveryStreamVersionId"] == "1"
    assert update[0]["DestinationId"] == "destinationId-000000000001"
    assert update[0]["ExtendedS3DestinationUpdate"]["BucketARN"] == "arn:aws:s3:::other"
    assert update[0]["ExtendedS3DestinationUpdate"]["Prefix"] == "new/"
    assert not call(f, "create_delivery_stream") and not [n for n, _ in f.calls if n.startswith("delete")]


def test_apply_a_changed_source_or_destination_kind_fails(apply_seed):
    raw = "arn:aws:kinesis:us-east-1:000000000000:stream/raw"
    f = Firehose([stream("direct"), stream("fed", source=raw), redshift()])
    text = (
        "delivery_streams:\n"
        "  - {name: direct, source: {stream: raw}, s3: {bucket: logs}}\n"
        "  - {name: fed, s3: {bucket: logs}}\n"
        "  - {name: warehouse, s3: {bucket: logs}}\n"
        "  - {name: ok, s3: {bucket: logs}}\n"
    )
    rows = apply_seed(text, f)
    assert [r[2] for r in rows] == ["failed", "failed", "failed", "created"]
    assert "source can't change" in rows[0][3] and "source can't change" in rows[1][3] and "isn't S3" in rows[2][3]
    assert not call(f, "update_destination")


def test_apply_with_a_given_role_creates_no_role(apply_seed):
    f = Firehose([stream("a")])
    rows = apply_seed("delivery_streams:\n  - {name: a, role: 'arn:aws:iam::0:role/mine', s3: {bucket: logs}}\n", f)
    assert rows == [["delivery stream", "a", "updated", ""]]  # the role differs
    assert call(f, "update_destination")[0]["ExtendedS3DestinationUpdate"]["RoleARN"] == "arn:aws:iam::0:role/mine"
    assert not apply_seed.iam.calls


def test_apply_reports_errors_and_goes_on(apply_seed):
    def boom(**kw):
        raise RuntimeError("nope")

    f = Firehose(create_delivery_stream=boom)
    f.found["b"] = stream("b", "logs")
    rows = apply_seed("delivery_streams:\n  - {name: a, s3: {bucket: logs}}\n  - {name: b, s3: {bucket: logs}}\n", f)
    assert rows[0][:3] == ["delivery stream", "a", "failed"] and "nope" in rows[0][3]
    assert rows[1][2] == "unchanged"


def test_apply_gives_up_when_it_never_gets_active(apply_seed, monkeypatch):
    monkeypatch.setattr(svc, "until", lambda cond, **kw: cond() and False)
    rows = apply_seed("delivery_streams:\n  - {name: a, s3: {bucket: logs}}\n", Firehose())
    assert rows[0][2] == "failed" and "still CREATING" in rows[0][3]


# --------------------------------------------------------------------------- validation


def problems(text, tmp_path):
    with pytest.raises(seed.SeedError) as info:
        seed.load_text(text, "seed.yaml", tmp_path)
    return [p.format("seed.yaml") for p in info.value.problems]


def test_validation(tmp_path):
    text = (
        "delivery_streams:\n"
        "  - {name: a}\n"
        "  - {name: b, s3: {}}\n"
        "  - {name: c, s3: {bucket: x, size: 1, buffer_seconds: 5, buffer_mb: 129, compression: RAR, prefix: 3}}\n"
        "  - {name: d, s3: {bucket: x, buffer_seconds: 900.5}, source: {queue: q}}\n"
        "  - {name: e, s3: {bucket: x}, source: {}}\n"
        "  - {name: a, s3: {bucket: x}, role: 7}\n"
    )
    got = problems(text, tmp_path)
    assert got == [
        "seed.yaml:2  delivery_streams[0]: 's3' is required: a mapping with at least a 'bucket'",
        "seed.yaml:3  delivery_streams[1].s3: 'bucket' is required (the name of a bucket)",
        "seed.yaml:4  delivery_streams[2].s3.size: unknown field "
        "(allowed: bucket, buffer_mb, buffer_seconds, compression, prefix)",
        "seed.yaml:4  delivery_streams[2].s3.prefix: must be text",
        "seed.yaml:4  delivery_streams[2].s3.buffer_seconds: must be between 60 and 900 (seconds, AWS limits)",
        "seed.yaml:4  delivery_streams[2].s3.buffer_mb: must be between 1 and 128 (MB, AWS limits)",
        "seed.yaml:4  delivery_streams[2].s3.compression: must be one of "
        "UNCOMPRESSED, GZIP, ZIP, Snappy, HADOOP_SNAPPY",
        "seed.yaml:5  delivery_streams[3].source.queue: unknown field (allowed: arn, stream)",
        "seed.yaml:5  delivery_streams[3].source: give exactly one of stream, arn",
        "seed.yaml:5  delivery_streams[3].s3.buffer_seconds: must be a whole number",
        "seed.yaml:6  delivery_streams[4].source: give exactly one of stream, arn",
        "seed.yaml:7  delivery_streams[5].name: duplicate name 'a' (also at delivery_streams[0])",
        "seed.yaml:7  delivery_streams[5].role: must be text",
    ]


def test_validation_warns_about_buckets_and_streams_outside_the_seed(tmp_path):
    ok = seed.load_text(
        "buckets: [{name: logs}]\nstreams: [{name: raw}]\n"
        "delivery_streams: [{name: a, source: {stream: raw}, s3: {bucket: logs}}, {name: b, s3: {bucket: far}}]\n",
        "seed.yaml",
        tmp_path,
    )
    assert [w for w in ok.warnings if "far" in w] and len(ok.warnings) == 1


# --------------------------------------------------------------------------- export and import


def test_export_and_import(monkeypatch, tmp_path):
    from awsemu import realaccount

    raw = "arn:aws:kinesis:us-east-1:000000000000:stream/raw"
    found = [
        stream("plain", "logs"),
        stream("tuned", "logs", "t/", 60, 1, "GZIP", source=raw),
        redshift(),
        stream("far", "elsewhere"),
    ]
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: Firehose(found))
    opts = seed.ExportOptions(None, None, True)  # type: ignore[arg-type]
    entries = svc.export(9297, opts)
    assert entries == [
        {"name": "far", "s3": {"bucket": "elsewhere"}},
        {"name": "plain", "s3": {"bucket": "logs"}},
        {
            "name": "tuned",
            "s3": {"bucket": "logs", "prefix": "t/", "buffer_seconds": 60, "buffer_mb": 1, "compression": "GZIP"},
            "source": {"stream": "raw"},
        },
    ]
    assert opts.notes == ["skipped delivery stream warehouse: its destination isn't S3"]
    seed.load_text(json.dumps({"version": 1, "delivery_streams": entries}), "seed.json", tmp_path)

    custom = stream("mine")
    custom["Destinations"][0]["ExtendedS3DestinationDescription"]["RoleARN"] = "arn:aws:iam::0:role/mine"
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: Firehose([custom]))
    assert svc.export(9297, seed.ExportOptions(None, None, True))[0]["role"] == "arn:aws:iam::0:role/mine"  # type: ignore[arg-type]

    monkeypatch.setattr(realaccount, "client", lambda sess, service: Firehose(found))
    imp = seed.ImportOptions(region="eu-west-1", account="123456789012", data={"buckets": [{"name": "logs"}]})
    assert [e["name"] for e in svc.seed_import(object(), imp)] == ["plain"]  # tuned: its stream isn't imported
    assert any("tuned" in n and "left out" in n for n in imp.notes) and any("far" in n for n in imp.notes)
    imp = seed.ImportOptions(
        region="eu-west-1", account="1", data={"buckets": [{"name": "logs"}], "streams": [{"name": "raw"}]}
    )
    kept = svc.seed_import(object(), imp)
    assert [e["name"] for e in kept] == ["plain", "tuned"] and all("role" not in e for e in kept)


# --------------------------------------------------------------------------- cost


def test_cost_counts_ingested_5kb_units():
    assert svc.cost({"operation": "PutRecordBatch", "bytes_in": 20_000}) == [("firehose.ingest_5kb", 4.0)]
    assert svc.cost({"operation": "PutRecord"}) == [("firehose.ingest_5kb", 1.0)]
    assert svc.cost({"operation": "ListDeliveryStreams"}) == []
    price, _ = cost.PRICES["firehose.ingest_5kb"]
    assert price * 200_000 == pytest.approx(0.029)  # a GB is 200,000 units of 5 KB
