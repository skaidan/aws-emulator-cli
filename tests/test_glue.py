"""``awsemu glue`` and the ``glue_databases`` seed section, with a fake Glue checked against botocore's model."""

import json

import pytest
from botocore.exceptions import ClientError

from awsemu import seed
from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.commands import glue as cmd
from awsemu.errors import UsageError
from awsemu.seeding import Report
from awsemu.services import glue as svc
from tests.test_ecr import conforms
from tests.test_services import FakeClient, patch_client

ACCOUNT = "000000000000"
BAD_NAME = "must be 1-255 characters: lowercase letters, digits, _ and - (Glue lowercases names)"
COLUMNS = {"id": "int", "name": "string"}
TABLES = (
    "glue_databases:\n  - name: analytics\n    description: Clicks\n    tables:\n"
    "      - {name: clicks, location: 's3://lake/clicks/', format: csv, header: true,"
    " columns: {id: int, name: string}}\n"
    "      - {name: events, location: 's3://lake/events/', format: json, columns: {id: int}}\n"
    "      - {name: facts, location: 's3://lake/facts/', format: parquet, columns: {id: int},"
    " partitions: {dt: string}}\n"
)


def missing(op):
    return ClientError({"Error": {"Code": "EntityNotFoundException", "Message": "Entity Not Found"}}, op)


def table_input(inp, database="analytics"):
    """What Glue stores for a ``TableInput`` (names and types lower case, as it does)."""
    out = {k: v for k, v in inp.items() if k != "StorageDescriptor"}
    sd = dict(inp.get("StorageDescriptor", {}))
    sd["Columns"] = [{"Name": c["Name"].lower(), "Type": c["Type"].lower()} for c in sd.get("Columns", [])]
    out["PartitionKeys"] = [
        {"Name": c["Name"].lower(), "Type": c["Type"].lower()} for c in inp.get("PartitionKeys", [])
    ]
    return {**out, "StorageDescriptor": sd, "DatabaseName": database, "CatalogId": ACCOUNT}


class Glue(FakeClient):
    """Databases and tables by name; every answer is checked against botocore."""

    def __init__(self, databases=("default",), tables=(), **more):
        self.dbs = {n: {"Name": n, "CatalogId": ACCOUNT} for n in databases}
        self.tabs = {(t["DatabaseName"], t["Name"]): t for t in tables}

        def get_database(Name):
            if Name not in self.dbs:
                raise missing("GetDatabase")
            return {"Database": self.dbs[Name]}

        def create_database(DatabaseInput):
            self.dbs[DatabaseInput["Name"]] = {**DatabaseInput, "CatalogId": ACCOUNT}
            return {}

        def update_database(Name, DatabaseInput):
            self.dbs[Name] = {**self.dbs[Name], **DatabaseInput}
            return {}

        def get_table(DatabaseName, Name):
            if (DatabaseName, Name) not in self.tabs:
                raise missing("GetTable")
            return {"Table": self.tabs[DatabaseName, Name]}

        def create_table(DatabaseName, TableInput):
            self.tabs[DatabaseName, TableInput["Name"]] = table_input(TableInput, DatabaseName)
            return {}

        def update_table(DatabaseName, TableInput):
            assert (DatabaseName, TableInput["Name"]) in self.tabs
            self.tabs[DatabaseName, TableInput["Name"]] = table_input(TableInput, DatabaseName)
            return {}

        responses = {
            "get_databases": lambda **kw: {"DatabaseList": list(self.dbs.values())},
            "get_tables": lambda DatabaseName, **kw: {
                "TableList": [t for (d, _), t in self.tabs.items() if d == DatabaseName]
            },
            "get_database": get_database,
            "create_database": create_database,
            "update_database": update_database,
            "get_table": get_table,
            "create_table": create_table,
            "update_table": update_table,
        }
        super().__init__(**{**responses, **more})
        self.paged = []

    def get_paginator(self, op):
        self.paged.append(op)
        paginator = super().get_paginator(op)
        pages = paginator.paginate
        paginator.paginate = lambda **kw: (conforms("glue", op, page) for page in pages(**kw))
        return paginator

    def __getattr__(self, op):
        call = super().__getattr__(op)
        return lambda **kwargs: conforms("glue", op, call(**kwargs))


def call(f, op):
    return [kw for name, kw in f.calls if name == op]


def stored(name, fmt="csv", location="s3://lake/clicks/", columns=None, database="analytics", **entry):
    """A table as Glue holds it, made the way a seed would."""
    return table_input(
        svc._input({"name": name, "format": fmt, "location": location, "columns": columns or COLUMNS, **entry}),
        database,
    )


def seed_of(text, tmp_path):
    return seed.load_text(text, "seed.yaml", tmp_path)


def apply_seed(monkeypatch, tmp_path, text, f):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    report = Report()
    svc.apply(seed_of(text, tmp_path), 9297, report)
    return report.rows


# --------------------------------------------------------------------------- ls, describe


@pytest.fixture
def glue(monkeypatch, running):
    f = Glue(
        ["default", "analytics"],
        [
            stored("clicks", header=True),
            stored("events", "json", "s3://lake/events/", {"id": "int"}),
            {**stored("odd"), "StorageDescriptor": {"Location": "s3://x/", "SerdeInfo": {"SerializationLibrary": "x"}}},
        ],
    )
    patch_client(monkeypatch, cmd, f)
    return f


def test_ls_table_and_json(runner, glue):
    out = runner.invoke(cli, ["glue", "ls"]).output
    assert "analytics" in out and "clicks" in out and "s3://lake/events/" in out and "other" in out
    assert json.loads(runner.invoke(cli, ["glue", "ls", "--json"]).output) == [
        {
            "database": "analytics",
            "table": "clicks",
            "format": "csv",
            "location": "s3://lake/clicks/",
            "columns": 2,
            "partitions": 0,
        },
        {
            "database": "analytics",
            "table": "events",
            "format": "json",
            "location": "s3://lake/events/",
            "columns": 1,
            "partitions": 0,
        },
        {"database": "analytics", "table": "odd", "format": "", "location": "s3://x/", "columns": 0, "partitions": 0},
    ]


def test_ls_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, Glue())
    assert "No tables" in runner.invoke(cli, ["glue", "ls"]).output


def test_names_details_and_describe(monkeypatch):
    f = Glue(["default", "analytics"], [stored("clicks")])
    assert svc.names(f) == ["default", "analytics"]
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    arn = f"arn:aws:glue:us-east-1:{ACCOUNT}:database/analytics"
    got = svc.describe(parse_arn(arn), 9297, arn)
    assert got["Database"]["Name"] == "analytics" and got["Tables"][0]["Name"] == "clicks"
    arn = f"arn:aws:glue:us-east-1:{ACCOUNT}:table/analytics/clicks"
    assert svc.describe(parse_arn(arn), 9297, arn)["Name"] == "clicks"
    for bad in ("catalog", "table/analytics", "database/"):
        with pytest.raises(UsageError):
            svc.describe(parse_arn(f"arn:aws:glue:us-east-1:{ACCOUNT}:{bad}"), 9297, bad)


# --------------------------------------------------------------------------- formats


@pytest.mark.parametrize(
    "fmt, header, serde",
    [
        ("csv", False, "LazySimpleSerDe"),
        ("csv", True, "LazySimpleSerDe"),
        ("json", False, "JsonSerDe"),
        ("parquet", False, "ParquetHiveSerDe"),
    ],
)
def test_format_round_trips_through_the_catalog(fmt, header, serde):
    entry = {"name": "t", "format": fmt, "location": "s3://b/p/", "columns": {"a": "int", "b": "string"}}
    if header:
        entry["header"] = True
    made = svc._input(entry)
    assert made["StorageDescriptor"]["SerdeInfo"]["SerializationLibrary"].endswith(serde)
    assert svc._state(made) == entry
    assert svc._same(table_input(made), entry)


def test_other_serdes_and_delimiters_are_not_a_format():
    base = {"StorageDescriptor": {"Location": "s3://b/", "SerdeInfo": {"SerializationLibrary": "x"}}}
    assert svc._format(base) == ""
    for lib, params, want in (
        ("org.apache.hadoop.hive.serde2.lazy.LazySimpleSerDe", {"field.delim": "|"}, ""),
        ("org.apache.hadoop.hive.serde2.lazy.LazySimpleSerDe", {}, ""),
        ("org.apache.hadoop.hive.serde2.OpenCSVSerde", {}, "csv"),
        ("org.apache.hive.hcatalog.data.JsonSerDe", {}, "json"),
    ):
        sd = {"SerdeInfo": {"SerializationLibrary": lib, "Parameters": params}}
        assert svc._format({"StorageDescriptor": sd}) == want


# --------------------------------------------------------------------------- apply


def test_apply_creates_databases_and_tables(monkeypatch, tmp_path):
    f = Glue()
    assert apply_seed(monkeypatch, tmp_path, TABLES, f) == [
        ["glue database", "analytics", "created", ""],
        ["glue table", "analytics.clicks", "created", ""],
        ["glue table", "analytics.events", "created", ""],
        ["glue table", "analytics.facts", "created", ""],
    ]
    assert f.dbs["analytics"]["Description"] == "Clicks"
    clicks = f.tabs["analytics", "clicks"]
    assert clicks["Parameters"] == {"classification": "csv", "skip.header.line.count": "1"}
    assert clicks["StorageDescriptor"]["Location"] == "s3://lake/clicks/"
    assert f.tabs["analytics", "facts"]["PartitionKeys"] == [{"Name": "dt", "Type": "string"}]


def test_apply_twice_is_unchanged_even_with_mixed_case_types(monkeypatch, tmp_path):
    f = Glue()
    apply_seed(monkeypatch, tmp_path, TABLES, f)
    again = apply_seed(monkeypatch, tmp_path, TABLES.replace("id: int, name: string", "id: INT, name: String"), f)
    assert [r[2] for r in again] == ["unchanged"] * 4
    assert not call(f, "update_table") and len(call(f, "create_table")) == 3


def test_apply_updates_what_differs(monkeypatch, tmp_path):
    f = Glue()
    apply_seed(monkeypatch, tmp_path, TABLES, f)
    changed = (
        TABLES.replace("Clicks", "More").replace("s3://lake/clicks/", "s3://lake/c2/").replace("header: true, ", "")
    )
    changed = changed.replace("format: json, columns: {id: int}", "format: json, columns: {id: int, kind: string}")
    changed = changed.replace("partitions: {dt: string}", "partitions: {dt: string, hr: string}")
    assert [r[2] for r in apply_seed(monkeypatch, tmp_path, changed, f)] == ["updated"] * 4
    assert f.dbs["analytics"]["Description"] == "More"
    assert f.tabs["analytics", "clicks"]["StorageDescriptor"]["Location"] == "s3://lake/c2/"
    assert "skip.header.line.count" not in f.tabs["analytics", "clicks"]["Parameters"]
    assert len(f.tabs["analytics", "events"]["StorageDescriptor"]["Columns"]) == 2
    assert len(f.tabs["analytics", "facts"]["PartitionKeys"]) == 2
    assert [r[2] for r in apply_seed(monkeypatch, tmp_path, changed, f)] == ["unchanged"] * 4


def test_apply_changes_the_format_and_never_deletes(monkeypatch, tmp_path):
    f = Glue(["analytics", "other"], [stored("clicks"), stored("old", database="analytics")])
    text = (
        "glue_databases:\n  - name: analytics\n    tables:\n"
        "      - {name: clicks, location: 's3://lake/clicks/', format: parquet, columns: {id: int, name: string}}\n"
    )
    assert apply_seed(monkeypatch, tmp_path, text, f)[1][2] == "updated"
    assert f.tabs["analytics", "clicks"]["StorageDescriptor"]["SerdeInfo"]["SerializationLibrary"].endswith(
        "ParquetHiveSerDe"
    )
    assert ("analytics", "old") in f.tabs and "other" in f.dbs and not call(f, "update_database")


def test_apply_reports_errors_and_goes_on(monkeypatch, tmp_path):
    def refuse(DatabaseInput):
        if DatabaseInput["Name"] == "bad":
            raise RuntimeError("boom")
        return {}

    f = Glue(create_database=refuse)
    text = (
        "glue_databases:\n  - name: bad\n"
        "    tables: [{name: t, location: 's3://b/', format: json, columns: {a: int}}]\n"
        "  - name: good\n"
    )
    assert apply_seed(monkeypatch, tmp_path, text, f) == [
        ["glue database", "bad", "failed", "boom"],
        ["glue database", "good", "created", ""],
    ]


def test_only_not_found_means_create(monkeypatch, tmp_path):
    def broken(**kw):
        raise ClientError({"Error": {"Code": "InternalServiceException", "Message": "down"}}, "GetDatabase")

    f = Glue(get_database=broken)
    rows = apply_seed(monkeypatch, tmp_path, "glue_databases:\n  - name: a\n", f)
    assert rows[0][2] == "failed" and not call(f, "create_database")


# --------------------------------------------------------------------------- validation


def problems(text, tmp_path):
    with pytest.raises(seed.SeedError) as info:
        seed_of(text, tmp_path)
    return [p.format("seed.yaml") for p in info.value.problems]


def test_validation(tmp_path):
    text = (
        "glue_databases:\n"
        "  - {description: x}\n"
        "  - {name: Upper}\n"
        "  - name: db\n"
        "    tables:\n"
        "      - {name: a, location: 'http://x', format: xml, columns: {}}\n"
        "      - {name: b, location: 's3://b/', format: json, header: true, columns: {id: ''}, partitions: [x]}\n"
        "      - {name: b, location: 's3://b/', format: csv, columns: {id: int}, size: 2}\n"
        "      - {name: c, format: csv}\n"
        "  - {name: db, tables: nope}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  glue_databases[0]: a non-empty 'name' is required",
        "seed.yaml:3  glue_databases[1].name: " + BAD_NAME,
        "seed.yaml:6  glue_databases[2].tables[0].location: 'location' is required: s3://BUCKET/PREFIX/",
        "seed.yaml:6  glue_databases[2].tables[0].format: 'format' is required: one of csv, json, parquet",
        "seed.yaml:6  glue_databases[2].tables[0].columns: 'columns' is required: a mapping of name to type",
        "seed.yaml:7  glue_databases[2].tables[1].header: only makes sense for csv",
        "seed.yaml:7  glue_databases[2].tables[1].columns.id: must be a column name and its type: {id: string}",
        "seed.yaml:7  glue_databases[2].tables[1].partitions: must be a mapping of name to type",
        "seed.yaml:8  glue_databases[2].tables[2].size: unknown field "
        "(allowed: columns, format, header, location, name, partitions)",
        "seed.yaml:8  glue_databases[2].tables[2].name: duplicate name 'b' (also at glue_databases[2].tables[1])",
        "seed.yaml:9  glue_databases[2].tables[3]: 'location' is required: s3://BUCKET/PREFIX/",
        "seed.yaml:9  glue_databases[2].tables[3]: 'columns' is required: a mapping of name to type",
        "seed.yaml:10  glue_databases[3].name: duplicate name 'db' (also at glue_databases[2])",
        "seed.yaml:10  glue_databases[3].tables: must be a list of tables",
    ]


# --------------------------------------------------------------------------- export, import


def test_export_round_trips_and_skips_what_isnt_a_format(monkeypatch, tmp_path):
    odd = {**stored("odd"), "StorageDescriptor": {"Location": "s3://x/", "SerdeInfo": {"SerializationLibrary": "x"}}}
    f = Glue()
    apply_seed(monkeypatch, tmp_path, TABLES, f)
    f.tabs["analytics", "odd"] = odd
    f.dbs["empty"] = {"Name": "empty", "CatalogId": ACCOUNT}
    opts = seed.ExportOptions(None, None, True)  # type: ignore[arg-type]
    out = svc.export(9297, opts)
    assert [d["name"] for d in out] == ["analytics", "empty"]  # the empty 'default' isn't worth a line
    assert [t["name"] for t in out[0]["tables"]] == ["clicks", "events", "facts"]
    assert out[0]["tables"][0] == {
        "name": "clicks",
        "location": "s3://lake/clicks/",
        "format": "csv",
        "columns": COLUMNS,
        "header": True,
    }
    assert opts.notes == ["skipped Glue table analytics.odd: not csv, json or parquet on S3"]
    exported = seed.load_text(json.dumps({"version": 1, "glue_databases": out}), "seed.json", tmp_path)
    report = Report()
    svc.apply(exported, 9297, report)  # through the patched client: the same fake
    assert {r[2] for r in report.rows} == {"unchanged"}


def test_import_reads_the_catalog_of_a_real_account(monkeypatch):
    from awsemu import realaccount

    f = Glue(["sales"], [stored("clicks", database="sales")])
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f)
    opts = seed.ImportOptions(region="eu-west-1", account="123456789012", data={})
    got = svc.seed_import(object(), opts)
    assert got[0]["name"] == "sales" and got[0]["tables"][0]["name"] == "clicks"
    assert not f.calls and set(f.paged) == {"get_databases", "get_tables"}


# --------------------------------------------------------------------------- botocore


def test_every_operation_awsemu_calls_exists_in_botocore_with_those_arguments(monkeypatch, tmp_path):
    import botocore.session
    from botocore import xform_name

    f = Glue(["old"], [stored("t", database="old")])
    apply_seed(monkeypatch, tmp_path, TABLES, f)
    apply_seed(monkeypatch, tmp_path, TABLES.replace("Clicks", "More").replace("format: json", "format: csv"), f)
    svc.tables(f)
    svc.details(9297, "analytics")
    svc.export(9297, seed.ExportOptions(None, None, True))  # type: ignore[arg-type]
    model = botocore.session.get_session().get_service_model("glue")
    ops = {xform_name(n): n for n in model.operation_names}
    asked = {name for name, _ in f.calls} | set(f.paged)
    assert {"create_database", "update_database", "create_table", "update_table", "get_database", "get_table"} <= asked
    for name, kwargs in f.calls:
        assert name in ops, f"glue has no operation {name}"
        assert set(kwargs) <= set(model.operation_model(ops[name]).input_shape.members)
    client = botocore.session.get_session().create_client(
        "glue", region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b"
    )
    assert set(f.paged) <= set(ops) and all(client.can_paginate(op) for op in f.paged)
