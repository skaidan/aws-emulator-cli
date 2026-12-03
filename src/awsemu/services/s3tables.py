"""Amazon S3 Tables: table buckets with their namespaces and tables (never the tables' data)."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report

FORMAT = "ICEBERG"  # the only table format S3 Tables has


def _buckets(c: Any) -> list[dict[str, Any]]:
    """The customer table buckets (AWS-managed ones aren't yours to seed)."""
    return [b for b in pages(c, "list_table_buckets", "tableBuckets") if b.get("type", "customer") == "customer"]


def _namespaces(c: Any, arn: str) -> list[str]:
    return [".".join(n["namespace"]) for n in pages(c, "list_namespaces", "namespaces", tableBucketARN=arn)]


def _tables(c: Any, arn: str, namespace: str | None = None) -> list[dict[str, Any]]:
    more: dict[str, Any] = {"namespace": namespace} if namespace else {}
    return pages(c, "list_tables", "tables", tableBucketARN=arn, **more)


def names(c: Any) -> list[str]:
    return [b["name"] for b in _buckets(c)]


def _bucket(c: Any, name: str) -> dict[str, Any]:
    for b in _buckets(c):
        if b["name"] == name:
            return b
    raise RuntimeErrorWithHint(f"no table bucket '{name}'", "List them with 'awsemu overview -s s3tables'.")


def details(port: int, name: str) -> Any:
    """The table bucket with its namespaces and tables."""
    c = clients.client("s3tables", port)
    arn = _bucket(c, name)["arn"]
    return {
        "TableBucket": clean(c.get_table_bucket(tableBucketARN=arn)),
        "Namespaces": _namespaces(c, arn),
        "Tables": _tables(c, arn),
    }


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:s3tables:REGION:ACCOUNT:bucket/NAME`` or ``.../bucket/NAME/table/ID``."""
    bucket, _, rest = a.rest.partition("/")
    if a.kind == "bucket" and bucket and not rest:
        return details(port, bucket)
    if a.kind == "bucket" and bucket and rest.startswith("table/") and rest[6:]:
        c = clients.client("s3tables", port)
        arn = _bucket(c, bucket)["arn"]
        for t in _tables(c, arn):
            if t["tableARN"] == full:
                ns = ".".join(t["namespace"])
                return clean(c.get_table(tableBucketARN=arn, namespace=ns, name=t["name"]))
        raise RuntimeErrorWithHint(f"no table {full}", "List them with 'awsemu describe' on the table bucket's ARN.")
    raise UsageError(
        f"no table bucket or table in {full}",
        "Use arn:aws:s3tables:REGION:ACCOUNT:bucket/NAME or bucket/NAME/table/ID.",
    )


def _apply_bucket(c: Any, name: str) -> tuple[str, str]:
    """``(status, ARN)``: the bucket is created when none has the name."""
    for b in _buckets(c):
        if b["name"] == name:
            return "unchanged", b["arn"]
    return "created", c.create_table_bucket(name=name)["arn"]


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Table buckets, their namespaces and tables by name: created when missing, never changed or deleted."""
    c = clients.client("s3tables", port)
    for entry in seed.section("table_buckets"):
        name = entry["name"]
        try:
            status, arn = _apply_bucket(c, name)
            report.add("s3 table bucket", name, status)
        except Exception as exc:
            report.add("s3 table bucket", name, "failed", clients.describe_error(exc))
            continue  # its namespaces would only fail too
        for ns in entry.get("namespaces", []):
            where = f"{name}/{ns['name']}"
            try:
                if ns["name"] in _namespaces(c, arn):
                    report.add("namespace", where, "unchanged")
                else:
                    c.create_namespace(tableBucketARN=arn, namespace=[ns["name"]])
                    report.add("namespace", where, "created")
            except Exception as exc:
                report.add("namespace", where, "failed", clients.describe_error(exc))
                continue
            have = {t["name"] for t in _tables(c, arn, ns["name"])}
            for table in ns.get("tables", []):
                label = f"{where}/{table['name']}"
                try:
                    if table["name"] in have:
                        report.add("iceberg table", label, "unchanged")
                    else:
                        c.create_table(
                            tableBucketARN=arn,
                            namespace=ns["name"],
                            name=table["name"],
                            format=table.get("format", FORMAT),
                        )
                        report.add("iceberg table", label, "created")
                except Exception as exc:
                    report.add("iceberg table", label, "failed", clients.describe_error(exc))


def _entries(c: Any) -> list[dict[str, Any]]:
    """``table_buckets`` for those of ``c``: names only, never what the tables hold."""
    out = []
    for b in _buckets(c):
        tables = _tables(c, b["arn"])
        spaces = []
        for ns in _namespaces(c, b["arn"]):
            found = [{"name": t["name"]} for t in tables if ".".join(t["namespace"]) == ns]
            spaces.append({"name": ns, **({"tables": found} if found else {})})
        out.append({"name": b["name"], **({"namespaces": spaces} if spaces else {})})
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("s3tables", port))


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``table_buckets`` of a real account (read-only): buckets, namespaces and table names, no data."""
    return _entries(realaccount.client(sess, "s3tables"))


SERVICE = Service(
    name="s3tables",
    label="S3 table buckets",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("table bucket", names),
    completions={"table-bucket": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="table_buckets",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "S3 Tables bills storage and requests by volume, which the proxy's log of calls doesn't show"},
)
