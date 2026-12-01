"""Amazon SQS: queues."""

from __future__ import annotations

import json
from typing import Any, TYPE_CHECKING, cast

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..awserrors import client_error, is_error
from . import Service, Snapshot, pages
from ..arns import Arn

if TYPE_CHECKING:
    from ..seeding import Report

PAGING = {"PageSize": 1000}  # sends MaxResults, so ListQueues returns a token


def queue_url(sqs: Any, queue: str) -> str:
    """Accept a queue name or a full URL."""
    if queue.startswith(("http://", "https://")):
        return queue
    return cast(str, sqs.get_queue_url(QueueName=queue)["QueueUrl"])


def queues(c: Any) -> list[str]:
    return [u.rsplit("/", 1)[-1] for u in pages(c, "list_queues", "QueueUrls", PaginationConfig=PAGING)]


def details(port: int, name: str) -> Any:
    q = clients.client("sqs", port)
    url = q.get_queue_url(QueueName=name)["QueueUrl"]
    return {"QueueUrl": url, **q.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]}


def describe(a: Arn, port: int, full: str) -> Any:
    return details(port, a.resource)


def watch(c: Any) -> Snapshot:
    out: Snapshot = {}
    for url in pages(c, "list_queues", "QueueUrls", PaginationConfig=PAGING):
        try:
            a = c.get_queue_attributes(QueueUrl=url, AttributeNames=["ApproximateNumberOfMessages"])
            out[("queue", url.rsplit("/", 1)[-1])] = int(a["Attributes"].get("ApproximateNumberOfMessages", 0))
        except client_error() as exc:
            if not is_error(exc, "NonExistentQueue", "QueueDoesNotExist"):
                raise
    return out


def _queue_attrs(q: dict[str, Any]) -> dict[str, str]:
    attrs = {}
    if q.get("fifo"):
        attrs["FifoQueue"] = "true"
    if "content_dedup" in q:
        attrs["ContentBasedDeduplication"] = "true" if q["content_dedup"] else "false"
    if "visibility_timeout" in q:
        attrs["VisibilityTimeout"] = str(q["visibility_timeout"])
    if "delay" in q:
        attrs["DelaySeconds"] = str(q["delay"])
    return attrs


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    sqs = clients.client("sqs", port)
    urls: dict[str, str] = {}
    results: dict[str, str] = {}
    for q in seed.section("queues"):
        name = q["name"]
        attrs = _queue_attrs(q)
        try:
            try:
                url = sqs.get_queue_url(QueueName=name)["QueueUrl"]
                current = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]
                changes = {k: v for k, v in attrs.items() if k != "FifoQueue" and current.get(k) != v}
                if changes:
                    sqs.set_queue_attributes(QueueUrl=url, Attributes=changes)
                results[name] = "updated" if changes else "unchanged"
            except client_error() as exc:
                if not is_error(exc, "NonExistentQueue", "QueueDoesNotExist"):
                    raise
                url = sqs.create_queue(QueueName=name, Attributes=attrs)["QueueUrl"]
                results[name] = "created"
            urls[name] = url
        except Exception as exc:
            report.add("queue", name, "failed", clients.describe_error(exc))
    # Dead-letter queues once every queue exists.
    for q in seed.section("queues"):
        name = q["name"]
        if name not in urls:
            continue
        detail = ""
        if q.get("dlq"):
            try:
                dlq_url = urls.get(q["dlq"]) or sqs.get_queue_url(QueueName=q["dlq"])["QueueUrl"]
                dlq_arn = sqs.get_queue_attributes(QueueUrl=dlq_url, AttributeNames=["QueueArn"])["Attributes"][
                    "QueueArn"
                ]
                wanted = {"deadLetterTargetArn": dlq_arn, "maxReceiveCount": int(q.get("max_receive", 5))}
                current = (
                    sqs.get_queue_attributes(QueueUrl=urls[name], AttributeNames=["RedrivePolicy"])
                    .get("Attributes", {})
                    .get("RedrivePolicy")
                )
                current_policy = json.loads(current) if current else {}
                if {k: str(v) for k, v in current_policy.items()} != {k: str(v) for k, v in wanted.items()}:
                    sqs.set_queue_attributes(QueueUrl=urls[name], Attributes={"RedrivePolicy": json.dumps(wanted)})
                    if results[name] == "unchanged":
                        results[name] = "updated"
                detail = f"dlq → {q['dlq']}"
            except Exception as exc:
                report.add("queue", name, "failed", f"dlq: {clients.describe_error(exc)}")
                continue
        report.add("queue", name, results[name], detail)


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    sqs = clients.client("sqs", port)
    queues = []
    for url in pages(sqs, "list_queues", "QueueUrls", PaginationConfig=PAGING):
        a = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]
        entry = {"name": url.rsplit("/", 1)[-1]}
        if a.get("FifoQueue") == "true":
            entry["fifo"] = True
            if a.get("ContentBasedDeduplication") == "true":
                entry["content_dedup"] = True
        if a.get("VisibilityTimeout", "30") != "30":
            entry["visibility_timeout"] = int(a["VisibilityTimeout"])
        if a.get("DelaySeconds", "0") != "0":
            entry["delay"] = int(a["DelaySeconds"])
        if a.get("RedrivePolicy"):
            rp = json.loads(a["RedrivePolicy"])
            entry["dlq"] = rp["deadLetterTargetArn"].rsplit(":", 1)[-1]
            entry["max_receive"] = int(rp.get("maxReceiveCount", 5))
        queues.append(entry)
    # DLQs first, for readability (apply doesn't care).
    dlqs = {q.get("dlq") for q in queues}
    queues.sort(key=lambda q: (q["name"] not in dlqs, q["name"]))
    return queues


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``queues`` of a real account (read-only), for ``awsemu seed import``."""
    sqs = realaccount.client(sess, "sqs")
    queues = []
    for url in pages(sqs, "list_queues", "QueueUrls", PaginationConfig=PAGING):
        a = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]
        entry: dict[str, Any] = {"name": url.rsplit("/", 1)[-1]}
        if a.get("FifoQueue") == "true":
            entry["fifo"] = True
            if a.get("ContentBasedDeduplication") == "true":
                entry["content_dedup"] = True
        if a.get("VisibilityTimeout", "30") != "30":
            entry["visibility_timeout"] = int(a["VisibilityTimeout"])
        if a.get("DelaySeconds", "0") != "0":
            entry["delay"] = int(a["DelaySeconds"])
        if a.get("RedrivePolicy"):
            rp = json.loads(a["RedrivePolicy"])
            entry["dlq"] = rp["deadLetterTargetArn"].rsplit(":", 1)[-1]
            entry["max_receive"] = int(rp.get("maxReceiveCount", 5))
        queues.append(entry)
    names = {q["name"] for q in queues}
    for q in queues:
        if q.get("dlq") and q["dlq"] not in names:
            opts.notes.append(f"queue {q['name']}: its dead-letter queue {q['dlq']} is elsewhere; left out")
            q.pop("dlq"), q.pop("max_receive", None)
    return queues


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    return [("sqs.fifo" if (call.get("resource") or "").endswith(".fifo") else "sqs.standard", 1)]


SERVICE = Service(
    name="sqs",
    label="SQS queues",
    names=queues,
    details=details,
    describe=describe,
    watch=watch,
    completions={"queue": lambda c, i: queues(c)},
    seed_section="queues",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
