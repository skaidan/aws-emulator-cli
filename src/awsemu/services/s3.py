"""Amazon S3: buckets and objects."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..awserrors import client_error, is_error
from . import COMPLETE_MAX, Service, Snapshot, clean, pages
from ..arns import Arn

if TYPE_CHECKING:
    from ..seeding import Report

UI_OBJECTS = 50  # objects shown by `awsemu ui`
WATCH_CAP = 1000  # objects counted per bucket by `awsemu watch`
PAGING = {"PageSize": 1000}  # sends MaxBuckets, so ListBuckets returns a token


def buckets(c: Any) -> list[str]:
    return pages(c, "list_buckets", "Buckets", "Name", PaginationConfig=PAGING)


def details(port: int, name: str) -> Any:
    s3 = clients.client("s3", port)
    resp = s3.list_objects_v2(Bucket=name, MaxKeys=UI_OBJECTS)
    objects = [
        {"Key": o["Key"], "Size": o.get("Size"), "LastModified": o.get("LastModified")}
        for o in resp.get("Contents", [])
    ]
    return {"Bucket": name, f"Objects (first {UI_OBJECTS})": objects, "More": bool(resp.get("IsTruncated"))}


def describe(a: Arn, port: int, full: str) -> Any:
    bucket, _, key = a.resource.partition("/")
    s3 = clients.client("s3", port)
    if key:
        return {"Bucket": bucket, "Key": key, **clean(s3.head_object(Bucket=bucket, Key=key))}
    s3.head_bucket(Bucket=bucket)
    count = s3.list_objects_v2(Bucket=bucket, MaxKeys=1000).get("KeyCount", 0)
    return {"Bucket": bucket, "Objects (first 1000)": count, **clean(s3.get_bucket_location(Bucket=bucket))}


def watch(c: Any) -> Snapshot:
    out: Snapshot = {}
    for b in pages(c, "list_buckets", "Buckets", PaginationConfig=PAGING):
        try:
            out[("bucket", b["Name"])] = c.list_objects_v2(Bucket=b["Name"], MaxKeys=WATCH_CAP).get("KeyCount", 0)
        except client_error() as exc:
            if not is_error(exc, "NoSuchBucket"):
                raise
    return out


def s3_paths(c: Any, incomplete: str) -> list[str]:
    scheme = "s3://" if incomplete.startswith("s3://") else ""
    text = incomplete[len(scheme) :]
    if "/" not in text:
        return [f"{scheme}{b['Name']}/" for b in pages(c, "list_buckets", "Buckets", PaginationConfig=PAGING)]
    bucket, prefix = text.split("/", 1)
    resp = c.list_objects_v2(Bucket=bucket, Prefix=prefix, Delimiter="/", MaxKeys=COMPLETE_MAX)
    keys = [p["Prefix"] for p in resp.get("CommonPrefixes", [])] + [o["Key"] for o in resp.get("Contents", [])]
    return [f"{scheme}{bucket}/{k}" for k in keys]


INLINE_LIMIT = 64 * 1024


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    s3 = clients.client("s3", port)
    for b in seed.section("buckets"):
        name = b["name"]
        try:
            try:
                s3.head_bucket(Bucket=name)
                result = "unchanged"
            except client_error() as exc:
                if not is_error(exc, "404", "NoSuchBucket", "NotFound"):
                    raise
                s3.create_bucket(Bucket=name)
                result = "created"
            written = 0
            for obj in b.get("objects") or []:
                for key, payload in seedlib.object_payloads(obj, seed.base_dir):
                    if isinstance(payload, Path):
                        s3.upload_file(str(payload), name, key)
                    else:
                        s3.put_object(Bucket=name, Key=key, Body=payload)
                    written += 1
            if written and result == "unchanged":
                result = "updated"
            report.add("bucket", name, result, f"{written} object(s) written" if written else "")
        except Exception as exc:
            report.add("bucket", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    s3 = clients.client("s3", port)
    buckets = []
    for b in pages(s3, "list_buckets", "Buckets", PaginationConfig=PAGING):
        entry: dict[str, Any] = {"name": b["Name"]}
        objects = []
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=b["Name"]):
            for o in page.get("Contents", []):
                key = o["Key"]
                body = None
                if o.get("Size", 0) <= INLINE_LIMIT:
                    raw = s3.get_object(Bucket=b["Name"], Key=key)["Body"].read()
                    try:
                        body = raw.decode("utf-8")
                    except UnicodeDecodeError:
                        body = None
                if body is not None:
                    objects.append({"key": key, "content": body})
                elif opts.objects_dir is not None:
                    dest = opts.objects_dir / b["Name"] / key
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    s3.download_file(b["Name"], key, str(dest))
                    objects.append({"key": key, "from": os.path.relpath(dest, opts.out_dir)})
                else:
                    opts.notes.append(f"skipped s3://{b['Name']}/{key} (binary or > 64 KiB; use --objects-dir)")
        if objects:
            entry["objects"] = objects
        buckets.append(entry)
    return buckets


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``buckets`` of a real account (read-only), for ``awsemu seed import``."""
    s3 = realaccount.client(sess, "s3")
    buckets = []
    for b in pages(s3, "list_buckets", "Buckets", PaginationConfig=PAGING):
        try:
            where = s3.get_bucket_location(Bucket=b["Name"]).get("LocationConstraint") or "us-east-1"
        except Exception:  # a bucket we can't read the location of is skipped
            opts.notes.append(f"skipped bucket {b['Name']} (couldn't read its Region)")
            continue
        if where == opts.region:
            buckets.append({"name": b["Name"]})
    return buckets


FREE_OPERATIONS = {"DeleteObject", "DeleteObjects", "AbortMultipartUpload", "DeleteBucket"}
PUT_CLASS = {  # billed like PUT; every other request like GET
    "PutObject",
    "CopyObject",
    "CompleteMultipartUpload",
    "CreateMultipartUpload",
    "UploadPart",
    "UploadPartCopy",
    "ListObjects",
    "ListObjectsV2",
    "ListObjectVersions",
    "ListBuckets",
    "ListMultipartUploads",
    "ListParts",
    "CreateBucket",
}


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    op = call["operation"]
    if op in FREE_OPERATIONS:
        return []
    return [("s3.put" if op in PUT_CLASS or op.startswith("Put") else "s3.get", 1)]


SERVICE = Service(
    name="s3",
    label="S3 buckets",
    names=buckets,
    details=details,
    describe=describe,
    watch=watch,
    completions={"s3path": s3_paths},
    seed_section="buckets",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
