"""Amazon S3 Vectors: vector buckets and their indexes (never the vectors)."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report

DATA_TYPE = "float32"  # the only vector type S3 Vectors has
DISTANCE = "cosine"


def names(c: Any) -> list[str]:
    return pages(c, "list_vector_buckets", "vectorBuckets", "vectorBucketName")


def _indexes(c: Any, bucket: str) -> list[str]:
    return pages(c, "list_indexes", "indexes", "indexName", vectorBucketName=bucket)


def _index(c: Any, bucket: str, name: str) -> dict[str, Any]:
    return dict(c.get_index(vectorBucketName=bucket, indexName=name)["index"])


def details(port: int, name: str) -> Any:
    """The vector bucket with its indexes (dimension, distance metric), never the vectors."""
    c = clients.client("s3vectors", port)
    if name not in names(c):
        raise RuntimeErrorWithHint(f"no vector bucket '{name}'", "List them with 'awsemu overview -s s3vectors'.")
    return {
        "VectorBucket": c.get_vector_bucket(vectorBucketName=name)["vectorBucket"],
        "Indexes": [_index(c, name, i) for i in _indexes(c, name)],
    }


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:s3vectors:REGION:ACCOUNT:bucket/NAME`` or ``.../bucket/NAME/index/INDEX``."""
    bucket, _, rest = a.rest.partition("/")
    if a.kind == "bucket" and bucket and not rest:
        return details(port, bucket)
    if a.kind == "bucket" and bucket and rest.startswith("index/") and rest[6:]:
        return _index(clients.client("s3vectors", port), bucket, rest[6:])
    raise UsageError(
        f"no vector bucket or index in {full}",
        "Use arn:aws:s3vectors:REGION:ACCOUNT:bucket/NAME or bucket/NAME/index/INDEX.",
    )


def _state(index: dict[str, Any]) -> dict[str, Any]:
    """What a seed says about an index (as S3 Vectors returns it), to compare with and to export."""
    return {
        "name": index["indexName"],
        "dimension": index["dimension"],
        "distance": index["distanceMetric"],
        "data_type": index["dataType"],
    }


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Vector buckets and their indexes by name: created when missing; an index can't change, so a
    different one is ``failed``; never deleted."""
    c = clients.client("s3vectors", port)
    for entry in seed.section("vector_buckets"):
        name = entry["name"]
        try:
            if name in names(c):
                report.add("vector bucket", name, "unchanged")
            else:
                c.create_vector_bucket(vectorBucketName=name)
                report.add("vector bucket", name, "created")
            have = _indexes(c, name)
        except Exception as exc:
            report.add("vector bucket", name, "failed", clients.describe_error(exc))
            continue  # its indexes would only fail too
        for index in entry.get("indexes", []):
            label = f"{name}/{index['name']}"
            want = {
                "name": index["name"],
                "dimension": index["dimension"],
                "distance": index.get("distance", DISTANCE),
                "data_type": index.get("data_type", DATA_TYPE),
            }
            try:
                if index["name"] in have:
                    now = _state(_index(c, name, index["name"]))
                    if now == want:
                        report.add("vector index", label, "unchanged")
                    else:
                        report.add(
                            "vector index",
                            label,
                            "failed",
                            f"exists with dimension {now['dimension']} and {now['distance']} distance; "
                            "an index can't be changed, give it another name",
                        )
                    continue
                c.create_index(
                    vectorBucketName=name,
                    indexName=want["name"],
                    dataType=want["data_type"],
                    dimension=want["dimension"],
                    distanceMetric=want["distance"],
                )
                report.add("vector index", label, "created")
            except Exception as exc:
                report.add("vector index", label, "failed", clients.describe_error(exc))


def _entries(c: Any) -> list[dict[str, Any]]:
    """``vector_buckets`` for those of ``c``: buckets and index settings, never vectors."""
    out = []
    for bucket in names(c):
        indexes = [_state(_index(c, bucket, i)) for i in _indexes(c, bucket)]
        out.append({"name": bucket, **({"indexes": indexes} if indexes else {})})
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("s3vectors", port))


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``vector_buckets`` of a real account (read-only): buckets and indexes, no vectors."""
    return _entries(realaccount.client(sess, "s3vectors"))


SERVICE = Service(
    name="s3vectors",
    label="S3 vector buckets",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("vector bucket", names),
    completions={"vector-bucket": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="vector_buckets",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "S3 Vectors bills storage and queries by volume, which the proxy's log of calls doesn't show"},
)
