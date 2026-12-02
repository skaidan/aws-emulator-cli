"""Amazon Data Firehose: delivery streams to S3 (the only destination seeds know), and putting records in them."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import UsageError
from ..grants import ensure_service_role
from ..waiting import until
from . import COMPLETE_MAX, Service, names_snapshot
from .events import is_local, shortcut_arn, shortcut_from_arn

if TYPE_CHECKING:
    from ..seeding import Report

ROLE_NAME = "awsemu-firehose-role"
DEFAULT_SECONDS, DEFAULT_MB, DEFAULT_COMPRESSION = 300, 5, "UNCOMPRESSED"  # what AWS uses when not told
BATCH = 500  # records PutRecordBatch takes at once
SOURCE_ACTIONS = ["kinesis:DescribeStream", "kinesis:GetShardIterator", "kinesis:GetRecords", "kinesis:ListShards"]


@dataclass
class StreamOut:
    """One delivery stream in ``awsemu firehose ls --json``."""

    name: str
    status: str
    source: str  # the Kinesis stream's ARN, "" for direct puts
    destination: str  # "s3://bucket/prefix", or the type of another destination ("redshift")


@dataclass
class PutOut:
    """What ``awsemu firehose put --json`` sends back."""

    stream: str
    sent: int
    failed: int
    errors: list[str]  # one "record N: code: message" per failed record (the first few)


def names(c: Any) -> list[str]:
    """Every delivery stream's name (boto3 has no paginator for this call)."""
    out: list[str] = []
    while True:
        page = c.list_delivery_streams(**({"ExclusiveStartDeliveryStreamName": out[-1]} if out else {}))
        out += page.get("DeliveryStreamNames", [])
        if not page.get("HasMoreDeliveryStreams") or not page.get("DeliveryStreamNames"):
            return out


def _describe(c: Any, name: str) -> dict[str, Any]:
    desc: dict[str, Any] = c.describe_delivery_stream(DeliveryStreamName=name)["DeliveryStreamDescription"]
    return desc


def _destination(desc: dict[str, Any]) -> dict[str, Any] | None:
    """The S3 settings of the stream's destination (ExtendedS3 or plain S3), None for any other kind."""
    for dest in desc.get("Destinations", []):
        found = dest.get("ExtendedS3DestinationDescription") or dest.get("S3DestinationDescription")
        if found:
            return dict(found)
    return None


def _source(desc: dict[str, Any]) -> str:
    return str(desc.get("Source", {}).get("KinesisStreamSourceDescription", {}).get("KinesisStreamARN", ""))


def _bucket(dest: dict[str, Any]) -> str:
    return str(dest.get("BucketARN", "")).split(":::", 1)[-1]


def _where(desc: dict[str, Any]) -> str:
    dest = _destination(desc)
    if dest:
        return f"s3://{_bucket(dest)}/{dest.get('Prefix', '')}"
    other = next((k for d in desc.get("Destinations", []) for k in d if k.endswith("DestinationDescription")), "")
    return other.removesuffix("DestinationDescription").lower()


def streams(c: Any) -> list[StreamOut]:
    out = []
    for name in names(c):
        d = _describe(c, name)
        out.append(StreamOut(name, d.get("DeliveryStreamStatus", ""), _source(d), _where(d)))
    return out


def details(port: int, name: str) -> Any:
    return _describe(clients.client("firehose", port), name)


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:firehose:REGION:ACCOUNT:deliverystream/NAME``."""
    if a.kind == "deliverystream" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no delivery stream in {full}", "Use arn:aws:firehose:REGION:ACCOUNT:deliverystream/NAME.")


def put(c: Any, stream: str, records: list[bytes]) -> PutOut:
    """Put ``records`` with PutRecordBatch, 500 at a time; failed records are counted and explained."""
    failed = 0
    errors: list[str] = []
    for start in range(0, len(records), BATCH):
        chunk = records[start : start + BATCH]
        resp = c.put_record_batch(DeliveryStreamName=stream, Records=[{"Data": r} for r in chunk])
        failed += resp.get("FailedPutCount", 0)
        for i, r in enumerate(resp.get("RequestResponses", [])):
            if "ErrorCode" in r and len(errors) < 5:
                errors.append(f"record {start + i + 1}: {r['ErrorCode']}: {r.get('ErrorMessage', '')}")
    return PutOut(stream, len(records) - failed, failed, errors)


def _wanted(entry: dict[str, Any], role: str) -> dict[str, Any]:
    s3 = entry["s3"]
    return {
        "RoleARN": role,
        "BucketARN": f"arn:aws:s3:::{s3['bucket']}",
        "Prefix": s3.get("prefix", ""),
        "BufferingHints": {
            "SizeInMBs": s3.get("buffer_mb", DEFAULT_MB),
            "IntervalInSeconds": s3.get("buffer_seconds", DEFAULT_SECONDS),
        },
        "CompressionFormat": s3.get("compression", DEFAULT_COMPRESSION),
    }


def _same(cur: dict[str, Any], wanted: dict[str, Any]) -> bool:
    now = {**cur, "Prefix": cur.get("Prefix", "")}
    return all(now.get(k) == v for k, v in wanted.items())


def _role(entry: dict[str, Any], port: int) -> str:
    if entry.get("role"):
        return str(entry["role"])
    iam = clients.client("iam", port)
    role = ensure_service_role(
        iam, ROLE_NAME, "firehose.amazonaws.com", "Created by awsemu for Firehose delivery streams"
    )
    if entry.get(
        "source"
    ):  # the emulator checks the role may read the source stream when the delivery stream is created
        doc = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": SOURCE_ACTIONS, "Resource": "*"}]}
        iam.put_role_policy(RoleName=ROLE_NAME, PolicyName="read-kinesis", PolicyDocument=json.dumps(doc))
    return role


def _active(f: Any, name: str) -> dict[str, Any]:
    """The stream's description once it is ACTIVE (the emulator takes a few seconds after creating it)."""
    desc: dict[str, Any] = {}

    def ready() -> bool:
        nonlocal desc
        desc = _describe(f, name)
        return desc.get("DeliveryStreamStatus") == "ACTIVE"

    if not until(ready, timeout=30):
        raise RuntimeError(f"the delivery stream is still {desc.get('DeliveryStreamStatus', 'not there')}")
    return desc


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Delivery streams by name: created, S3 destination updated when different, never deleted."""
    f = clients.client("firehose", port)
    for entry in seed.section("delivery_streams"):
        name = entry["name"]
        try:
            role = _role(entry, port)
            wanted = _wanted(entry, role)
            source = shortcut_arn(entry["source"], port) if entry.get("source") else ""
            try:
                cur = _describe(f, name)
            except client_error() as exc:
                if not is_error(exc, "ResourceNotFound"):
                    raise
                args: dict[str, Any] = {"DeliveryStreamName": name, "ExtendedS3DestinationConfiguration": wanted}
                if source:
                    args["DeliveryStreamType"] = "KinesisStreamAsSource"
                    args["KinesisStreamSourceConfiguration"] = {"KinesisStreamARN": source, "RoleARN": role}
                f.create_delivery_stream(**args)
                _active(f, name)
                report.add("delivery stream", name, "created")
                continue
            if _source(cur) != source:
                raise RuntimeError("a delivery stream's source can't change: delete it first")
            dest = _destination(cur)
            if dest is None:
                raise RuntimeError("its destination isn't S3, which a seed can't change")
            if _same(dest, wanted):
                report.add("delivery stream", name, "unchanged")
                continue
            cur = _active(f, name)
            f.update_destination(
                DeliveryStreamName=name,
                CurrentDeliveryStreamVersionId=cur["VersionId"],
                DestinationId=cur["Destinations"][0]["DestinationId"],
                ExtendedS3DestinationUpdate=wanted,
            )
            report.add("delivery stream", name, "updated")
        except Exception as exc:
            report.add("delivery stream", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str], keep_role: bool) -> list[dict[str, Any]]:
    """``delivery_streams`` for those of ``c``: S3 destinations only, the others are skipped with a note."""
    out = []
    for name in names(c):
        d = _describe(c, name)
        dest = _destination(d)
        if dest is None:
            notes.append(f"skipped delivery stream {name}: its destination isn't S3")
            continue
        s3: dict[str, Any] = {"bucket": _bucket(dest)}
        hints = dest.get("BufferingHints", {})
        for key, value, default in (
            ("prefix", dest.get("Prefix", ""), ""),
            ("buffer_seconds", hints.get("IntervalInSeconds", DEFAULT_SECONDS), DEFAULT_SECONDS),
            ("buffer_mb", hints.get("SizeInMBs", DEFAULT_MB), DEFAULT_MB),
            ("compression", dest.get("CompressionFormat", DEFAULT_COMPRESSION), DEFAULT_COMPRESSION),
        ):
            if value != default:
                s3[key] = value
        entry: dict[str, Any] = {"name": name, "s3": s3}
        if _source(d):
            entry["source"] = shortcut_from_arn(_source(d))
        role = dest.get("RoleARN", "")
        if keep_role and not role.endswith(f":role/{ROLE_NAME}"):
            entry["role"] = role
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("firehose", port), opts.notes, True)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``delivery_streams`` of a real account (read-only): those whose bucket (and source) were imported too."""
    buckets = {b["name"] for b in opts.data.get("buckets", [])}
    kept = []
    for entry in _entries(realaccount.client(sess, "firehose"), opts.notes, False):
        if entry["s3"]["bucket"] in buckets and (not entry.get("source") or is_local(entry["source"], opts.data)):
            kept.append(entry)
        else:
            opts.notes.append(f"delivery stream {entry['name']}: left out (its bucket or source isn't imported)")
    return kept


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Ingestion is billed per GB in 5 KB steps per record; a batch is counted by its request bytes (errs high)."""
    if call["operation"] not in ("PutRecord", "PutRecordBatch"):
        return []
    return [("firehose.ingest_5kb", max(1.0, float(call.get("bytes_in") or 0) / 5_000))]


SERVICE = Service(
    name="firehose",
    label="Firehose delivery streams",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("delivery stream", names),
    completions={"delivery-stream": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="delivery_streams",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
