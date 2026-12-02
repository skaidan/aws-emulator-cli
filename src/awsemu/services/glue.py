"""AWS Glue Data Catalog: databases and their tables (never data), as Athena reads them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report

TEXT_IN = "org.apache.hadoop.mapred.TextInputFormat"
TEXT_OUT = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
PARQUET_IN = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
PARQUET_OUT = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"
# format -> (InputFormat, OutputFormat, SerDe); what Athena's own DDL stores for each
FORMATS = {
    "csv": (TEXT_IN, TEXT_OUT, "org.apache.hadoop.hive.serde2.lazy.LazySimpleSerDe"),
    "json": (TEXT_IN, TEXT_OUT, "org.openx.data.jsonserde.JsonSerDe"),
    "parquet": (PARQUET_IN, PARQUET_OUT, "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"),
}
SERDE_FORMATS = {  # SerDe class -> format, for tables made by other tools
    "org.apache.hadoop.hive.serde2.lazy.LazySimpleSerDe": "csv",
    "org.apache.hadoop.hive.serde2.OpenCSVSerde": "csv",
    "org.openx.data.jsonserde.JsonSerDe": "json",
    "org.apache.hive.hcatalog.data.JsonSerDe": "json",
    "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe": "parquet",
}
HEADER = "skip.header.line.count"


@dataclass
class TableOut:
    """One table in ``awsemu glue ls --json``."""

    database: str
    table: str
    format: str  # csv, json, parquet, or "" for anything else
    location: str
    columns: int
    partitions: int  # partition keys


def names(c: Any) -> list[str]:
    return [d["Name"] for d in pages(c, "get_databases", "DatabaseList")]


def _tables(c: Any, database: str) -> list[dict[str, Any]]:
    return list(pages(c, "get_tables", "TableList", DatabaseName=database))


def _format(table: dict[str, Any]) -> str:
    """csv, json or parquet; "" for anything else (other SerDe, a delimiter other than a comma)."""
    serde = table.get("StorageDescriptor", {}).get("SerdeInfo", {})
    lib = serde.get("SerializationLibrary", "")
    found = SERDE_FORMATS.get(lib, "")
    # LazySimpleSerDe without field.delim splits on ^A; OpenCSVSerde splits on commas by default
    default = "," if lib.endswith("OpenCSVSerde") else ""
    if found == "csv" and serde.get("Parameters", {}).get("field.delim", default) != ",":
        return ""
    return found


def tables(c: Any) -> list[TableOut]:
    out = []
    for db in names(c):
        for t in _tables(c, db):
            sd = t.get("StorageDescriptor", {})
            out.append(
                TableOut(
                    db,
                    t["Name"],
                    _format(t),
                    sd.get("Location", ""),
                    len(sd.get("Columns", [])),
                    len(t.get("PartitionKeys", [])),
                )
            )
    return out


def details(port: int, name: str) -> Any:
    """The database and its tables with their columns."""
    c = clients.client("glue", port)
    return {"Database": c.get_database(Name=name)["Database"], "Tables": _tables(c, name)}


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:glue:REGION:ACCOUNT:database/NAME`` or ``.../table/DATABASE/NAME``."""
    if a.kind == "database" and a.rest:
        return details(port, a.rest)
    db, _, table = a.rest.partition("/")
    if a.kind == "table" and db and table:
        return clients.client("glue", port).get_table(DatabaseName=db, Name=table)["Table"]
    raise UsageError(
        f"no database or table in {full}", "Use arn:aws:glue:REGION:ACCOUNT:database/NAME or table/DB/NAME."
    )


def _cols(items: list[dict[str, Any]]) -> dict[str, str]:
    return {i["Name"]: i["Type"] for i in items}


def _norm(types: dict[str, str]) -> list[tuple[str, str]]:
    """Glue keeps names and types in lower case, so compare them that way (and in order)."""
    return [(k.lower(), v.lower().replace(" ", "")) for k, v in types.items()]


def _state(table: dict[str, Any]) -> dict[str, Any]:
    """What a seed says about ``table`` (as Glue returns it), to compare with and to export."""
    sd = table.get("StorageDescriptor", {})
    fmt = _format(table)
    params = {**sd.get("SerdeInfo", {}).get("Parameters", {}), **table.get("Parameters", {})}
    out: dict[str, Any] = {
        "name": table["Name"],
        "location": sd.get("Location", ""),
        "format": fmt,
        "columns": _cols(sd.get("Columns", [])),
    }
    if fmt == "csv" and params.get(HEADER) == "1":
        out["header"] = True
    if table.get("PartitionKeys"):
        out["partitions"] = _cols(table["PartitionKeys"])
    return out


def _input(entry: dict[str, Any]) -> dict[str, Any]:
    """The ``TableInput`` of a seed's table."""
    fmt = entry["format"]
    inp, out, serde = FORMATS[fmt]
    params = {"classification": fmt}
    serde_params: dict[str, str] = {}
    if fmt == "csv":
        serde_params["field.delim"] = ","
        if entry.get("header"):
            params[HEADER] = "1"
    table: dict[str, Any] = {
        "Name": entry["name"],
        "TableType": "EXTERNAL_TABLE",
        "Parameters": params,
        "PartitionKeys": [{"Name": k, "Type": v} for k, v in entry.get("partitions", {}).items()],
        "StorageDescriptor": {
            "Columns": [{"Name": k, "Type": v} for k, v in entry["columns"].items()],
            "Location": entry["location"],
            "InputFormat": inp,
            "OutputFormat": out,
            "SerdeInfo": {"SerializationLibrary": serde, **({"Parameters": serde_params} if serde_params else {})},
        },
    }
    return table


def _same(cur: dict[str, Any], entry: dict[str, Any]) -> bool:
    now = _state(cur)
    return (
        now["location"] == entry["location"]
        and now["format"] == entry["format"]
        and bool(now.get("header")) == bool(entry.get("header"))
        and _norm(now["columns"]) == _norm(entry["columns"])
        and _norm(now.get("partitions", {})) == _norm(entry.get("partitions", {}))
    )


def _apply_database(c: Any, entry: dict[str, Any]) -> str:
    name = entry["name"]
    wanted = {"Name": name, **({"Description": entry["description"]} if "description" in entry else {})}
    try:
        cur = c.get_database(Name=name)["Database"]
    except client_error() as exc:
        if not is_error(exc, "EntityNotFound"):
            raise
        c.create_database(DatabaseInput=wanted)
        return "created"
    if "description" in entry and cur.get("Description", "") != entry["description"]:
        c.update_database(Name=name, DatabaseInput=wanted)
        return "updated"
    return "unchanged"


def _apply_table(c: Any, database: str, entry: dict[str, Any]) -> str:
    try:
        cur = c.get_table(DatabaseName=database, Name=entry["name"])["Table"]
    except client_error() as exc:
        if not is_error(exc, "EntityNotFound"):
            raise
        c.create_table(DatabaseName=database, TableInput=_input(entry))
        return "created"
    if _same(cur, entry):
        return "unchanged"
    c.update_table(DatabaseName=database, TableInput=_input(entry))
    return "updated"


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Databases and their tables by name: created, updated when different, never deleted."""
    c = clients.client("glue", port)
    for entry in seed.section("glue_databases"):
        name = entry["name"]
        try:
            report.add("glue database", name, _apply_database(c, entry))
        except Exception as exc:
            report.add("glue database", name, "failed", clients.describe_error(exc))
            continue  # its tables would only fail too
        for table in entry.get("tables", []):
            try:
                report.add("glue table", f"{name}.{table['name']}", _apply_table(c, name, table))
            except Exception as exc:
                report.add("glue table", f"{name}.{table['name']}", "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``glue_databases`` for those of ``c``; a table that isn't csv, json or parquet is skipped with a note."""
    out = []
    for d in pages(c, "get_databases", "DatabaseList"):
        found = _tables(c, d["Name"])
        if d["Name"] == "default" and not found and not d.get("Description"):
            continue  # the emulator (and Glue accounts) always have one
        entry: dict[str, Any] = {"name": d["Name"]}
        if d.get("Description"):
            entry["description"] = d["Description"]
        kept = []
        for t in found:
            state = _state(t)
            if not state["format"] or not state["location"].startswith("s3://"):
                notes.append(f"skipped Glue table {d['Name']}.{t['Name']}: not csv, json or parquet on S3")
                continue
            kept.append(state)
        if kept:
            entry["tables"] = kept
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("glue", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``glue_databases`` of a real account (read-only): the catalog, never the data it points at."""
    return _entries(realaccount.client(sess, "glue"), opts.notes)


SERVICE = Service(
    name="glue",
    label="Glue databases",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("database", names),
    completions={
        "glue-database": lambda c, i: names(c)[:COMPLETE_MAX],
    },
    seed_section="glue_databases",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "the Data Catalog is free for the first million objects, and a seed never gets near that"},
)
