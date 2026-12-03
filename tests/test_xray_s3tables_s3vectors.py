# ruff: noqa: E501  (seed snippets and expected messages are one-liners, easier to read next to each other)
"""X-Ray sampling rules, S3 Tables table buckets and S3 Vectors vector buckets, with fakes shaped like botocore's model."""

import json
from datetime import datetime

import pytest

from awsemu import seed
from awsemu.arns import parse_arn
from awsemu.errors import RuntimeErrorWithHint, UsageError
from awsemu.seeding import Report
from awsemu.services import s3tables, s3vectors, xray
from tests.test_acm_route53_cloudwatch import Checked, apply_seed, boom, export_opts, import_opts, problems, seed_of

botocore_session = pytest.importorskip("botocore.session").get_session()
for _service in ("xray", "s3tables", "s3vectors"):
    try:
        botocore_session.get_service_model(_service)
    except Exception:  # an older botocore doesn't have the model: nothing to check the fakes against
        pytest.skip(f"this botocore has no {_service} model", allow_module_level=True)

WHEN = datetime(2026, 12, 3, 8, 0)
ACCOUNT = "arn:aws:{}:us-east-1:000000000000:"


# --------------------------------------------------------------------------- X-Ray


def rule(name, priority=100, rate=0.5, reservoir=1, **more):
    return {
        "RuleName": name,
        "RuleARN": f"{ACCOUNT.format('xray')}sampling-rule/{name}",
        "ResourceARN": "*",
        "Priority": priority,
        "FixedRate": rate,
        "ReservoirSize": reservoir,
        "ServiceName": "*",
        "ServiceType": "*",
        "Host": "*",
        "HTTPMethod": "*",
        "URLPath": "*",
        "Version": 1,
        "Attributes": {},
        **more,
    }


def group(name, expression=""):
    return {
        "GroupName": name,
        "GroupARN": f"{ACCOUNT.format('xray')}group/{name}/abc123",
        **({"FilterExpression": expression} if expression else {}),
    }


class XRay(Checked):
    service = "xray"

    def __init__(self, rules=(), groups=(), **more):
        self.rules = [rule("Default", 10000, 0.05), *rules]
        self.groups = [group("Default"), *groups]

        def record(r):
            return {"SamplingRule": r, "CreatedAt": WHEN, "ModifiedAt": WHEN}

        def create(SamplingRule):
            self.rules.append({**rule(SamplingRule["RuleName"]), **SamplingRule, "Attributes": {}})
            return {"SamplingRuleRecord": record(self.rules[-1])}

        def update(SamplingRuleUpdate):
            (found,) = [r for r in self.rules if r["RuleName"] == SamplingRuleUpdate["RuleName"]]
            found.update(SamplingRuleUpdate)
            return {"SamplingRuleRecord": record(found)}

        super().__init__(
            **{
                "get_groups": lambda **kw: {"Groups": self.groups},
                "get_sampling_rules": lambda **kw: {"SamplingRuleRecords": [record(r) for r in self.rules]},
                "create_sampling_rule": create,
                "update_sampling_rule": update,
                **more,
            }
        )


def test_xray_names_leave_out_the_default_group_and_rule_and_prefix_rules():
    f = XRay([rule("checkout")], [group("web", 'service("web")')])
    assert xray.names(f) == ["web", "rule:checkout"]
    assert xray.snapshot(f) == {("group", "web"): None, ("sampling rule", "checkout"): None}
    assert xray.SERVICE.completions["xray-group"](f, "") == ["web"]
    assert xray.SERVICE.completions["sampling-rule"](f, "") == ["checkout"]


def test_xray_details_and_describe(monkeypatch):
    f = XRay([rule("checkout")], [group("web", 'service("web")')])
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    assert xray.details(9297, "web")["FilterExpression"] == 'service("web")'
    assert xray.details(9297, "Default")["GroupName"] == "Default"  # hidden from overview, not from describe
    assert xray.details(9297, "rule:checkout")["SamplingRule"]["Priority"] == 100
    base = ACCOUNT.format("xray")
    assert xray.describe(parse_arn(f"{base}group/web/abc123"), 9297, "x")["GroupName"] == "web"
    assert (
        xray.describe(parse_arn(f"{base}sampling-rule/checkout"), 9297, "x")["SamplingRule"]["RuleName"] == "checkout"
    )
    with pytest.raises(RuntimeErrorWithHint, match="no group 'nope'"):
        xray.details(9297, "nope")
    with pytest.raises(RuntimeErrorWithHint, match="no sampling rule 'nope'"):
        xray.details(9297, "rule:nope")
    with pytest.raises(UsageError):
        xray.describe(parse_arn(f"{base}other/x"), 9297, "x")


RULES = (
    "sampling_rules:\n"
    "  - {name: checkout, priority: 100, fixed_rate: 0.5, reservoir_size: 2, service_name: shop, url_path: /pay*}\n"
    "  - {name: health, priority: 50, fixed_rate: 0}\n"
)


def test_xray_apply_creates_updates_and_leaves_the_rest(monkeypatch, tmp_path):
    f = XRay([rule("health", 50, 0.0, 0)])
    rows = apply_seed(xray, monkeypatch, tmp_path, RULES, f)
    assert [r[:3] for r in rows] == [["sampling rule", "checkout", "created"], ["sampling rule", "health", "unchanged"]]
    (made,) = f.asked("create_sampling_rule")
    assert made["SamplingRule"] == {
        "RuleName": "checkout",
        "Priority": 100,
        "FixedRate": 0.5,
        "ReservoirSize": 2,
        "ServiceName": "shop",
        "ServiceType": "*",
        "Host": "*",
        "HTTPMethod": "*",
        "URLPath": "/pay*",
        "ResourceARN": "*",
        "Version": 1,
    }
    assert [r[2] for r in apply_seed(xray, monkeypatch, tmp_path, RULES, f)] == ["unchanged", "unchanged"]
    assert len(f.asked("create_sampling_rule")) == 1 and not f.asked("update_sampling_rule")
    assert [r["RuleName"] for r in f.rules] == ["Default", "health", "checkout"]  # never deleted, Default untouched


@pytest.mark.parametrize(
    "change",
    [{"Priority": 7}, {"FixedRate": 0.9}, {"ReservoirSize": 9}, {"ServiceName": "x"}, {"URLPath": "/x"}, {"Host": "h"}],
)
def test_xray_apply_updates_when_any_field_differs(monkeypatch, tmp_path, change):
    f = XRay([rule("health", 50, 0.0, 0, **change)])
    rows = apply_seed(
        xray, monkeypatch, tmp_path, "sampling_rules:\n  - {name: health, priority: 50, fixed_rate: 0}\n", f
    )
    assert rows[0][2] == "updated"
    assert f.asked("update_sampling_rule")[0]["SamplingRuleUpdate"]["RuleName"] == "health"
    assert f.rules[1]["Priority"] == 50 and f.rules[1]["FixedRate"] == 0 and f.rules[1]["ReservoirSize"] == 0


def test_xray_apply_reports_a_failure_and_goes_on(monkeypatch, tmp_path):
    f = XRay(create_sampling_rule=boom("limit"))
    rows = apply_seed(xray, monkeypatch, tmp_path, RULES, f)
    assert [r[2:] for r in rows] == [["failed", "limit"]] * 2


def test_xray_validation(tmp_path):
    text = (
        "sampling_rules:\n  - {name: a, priority: 0, fixed_rate: 2, reservoir_size: -1, host: ''}\n"
        "  - {name: a, priority: x}\n  - {name: b}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  sampling_rules[0].priority: must be from 1 to 9999",
        "seed.yaml:2  sampling_rules[0].fixed_rate: must be a number from 0 to 1",
        "seed.yaml:2  sampling_rules[0].reservoir_size: must not be negative",
        "seed.yaml:2  sampling_rules[0].host: must be text ('*' matches anything)",
        "seed.yaml:3  sampling_rules[1].name: duplicate name 'a' (also at sampling_rules[0])",
        "seed.yaml:3  sampling_rules[1].priority: must be a whole number from 1 to 9999",
        "seed.yaml:3  sampling_rules[1]: 'fixed_rate' is required: a number from 0 to 1",
        "seed.yaml:4  sampling_rules[2]: 'priority' is required: a whole number from 1 to 9999",
        "seed.yaml:4  sampling_rules[2]: 'fixed_rate' is required: a number from 0 to 1",
    ]


def test_xray_export_skips_the_default_rule_and_rules_with_attributes(monkeypatch, tmp_path):
    f = XRay([rule("checkout", 100, 0.5, 2, ServiceName="shop"), rule("tagged", Attributes={"k": "v"})], [group("web")])
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    opts = export_opts()
    out = xray.export(9297, opts)
    assert out == [
        {"name": "checkout", "priority": 100, "fixed_rate": 0.5, "reservoir_size": 2, "service_name": "shop"}
    ]
    assert opts.notes == ["sampling rule tagged left out: attributes can't be in a seed"]
    seed.load_text(json.dumps({"version": 1, "sampling_rules": out}), "seed.json", tmp_path)
    assert not f.asked("get_trace_summaries") and not f.asked("batch_get_traces")


def test_xray_import_reads_a_real_account(monkeypatch):
    from awsemu import realaccount

    f = XRay([rule("checkout")])
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f)
    assert xray.seed_import(object(), import_opts())[0]["name"] == "checkout"
    assert {op for op, _ in f.calls} == {"get_sampling_rules"}


# --------------------------------------------------------------------------- S3 Tables


def bucket(name, kind="customer"):
    return {
        "arn": f"{ACCOUNT.format('s3tables')}bucket/{name}",
        "name": name,
        "ownerAccountId": "000000000000",
        "createdAt": WHEN,
        "tableBucketId": f"id-{name}",
        "type": kind,
    }


class S3Tables(Checked):
    service = "s3tables"

    def __init__(self, buckets=(), namespaces=None, tables=None, **more):
        self.buckets = list(buckets)
        self.namespaces = {k: list(v) for k, v in (namespaces or {}).items()}  # bucket arn -> names
        self.tables = list(tables or [])  # (bucket arn, namespace, name)

        def create_bucket(name):
            self.buckets.append(bucket(name))
            return {"arn": self.buckets[-1]["arn"]}

        def create_namespace(tableBucketARN, namespace):
            self.namespaces.setdefault(tableBucketARN, []).append(namespace[0])
            return {"tableBucketARN": tableBucketARN, "namespace": namespace}

        def create_table(tableBucketARN, namespace, name, format):
            assert format == "ICEBERG"
            self.tables.append((tableBucketARN, namespace, name))
            return {"tableARN": f"{tableBucketARN}/table/t-{name}", "versionToken": "v1"}

        def list_tables(tableBucketARN, namespace=None):
            return {
                "tables": [
                    {
                        "namespace": [ns],
                        "name": n,
                        "type": "customer",
                        "tableARN": f"{arn}/table/t-{n}",
                        "createdAt": WHEN,
                        "modifiedAt": WHEN,
                    }
                    for arn, ns, n in self.tables
                    if arn == tableBucketARN and namespace in (None, ns)
                ]
            }

        def get_table(tableBucketARN, namespace, name):
            return {
                "name": name,
                "type": "customer",
                "tableARN": f"{tableBucketARN}/table/t-{name}",
                "namespace": [namespace],
                "versionToken": "v1",
                "format": "ICEBERG",
                "createdAt": WHEN,
                "createdBy": "000000000000",
                "modifiedAt": WHEN,
                "modifiedBy": "000000000000",
                "ownerAccountId": "000000000000",
                "warehouseLocation": "s3://x--table-s3",
            }

        super().__init__(
            **{
                "list_table_buckets": lambda **kw: {"tableBuckets": self.buckets},
                "create_table_bucket": create_bucket,
                "get_table_bucket": lambda tableBucketARN: [b for b in self.buckets if b["arn"] == tableBucketARN][0],
                "list_namespaces": lambda tableBucketARN: {
                    "namespaces": [
                        {"namespace": [n], "createdAt": WHEN, "createdBy": "0", "ownerAccountId": "0"}
                        for n in self.namespaces.get(tableBucketARN, [])
                    ]
                },
                "create_namespace": create_namespace,
                "list_tables": list_tables,
                "create_table": create_table,
                "get_table": get_table,
                **more,
            }
        )


LAKE = ACCOUNT.format("s3tables") + "bucket/lake"
TABLES = (
    "table_buckets:\n"
    "  - name: lake\n    namespaces:\n      - {name: sales, tables: [{name: orders}, {name: refunds, format: ICEBERG}]}\n      - {name: empty}\n"
    "  - {name: other-lake}\n"
)


def test_s3tables_names_ignore_aws_managed_buckets():
    assert s3tables.names(S3Tables([bucket("lake"), bucket("aws-s3", "aws")])) == ["lake"]


def test_s3tables_details_and_describe(monkeypatch):
    f = S3Tables([bucket("lake")], {LAKE: ["sales"]}, [(LAKE, "sales", "orders")])
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    found = s3tables.details(9297, "lake")
    assert found["TableBucket"]["name"] == "lake" and found["Namespaces"] == ["sales"]
    assert [t["name"] for t in found["Tables"]] == ["orders"]
    assert s3tables.describe(parse_arn(LAKE), 9297, LAKE)["Namespaces"] == ["sales"]
    table = f"{LAKE}/table/t-orders"
    assert s3tables.describe(parse_arn(table), 9297, table)["format"] == "ICEBERG"
    for bad in ("bucket/nope", "bucket/lake/table/missing", "other/x", "bucket/lake/thing/x"):
        arn = ACCOUNT.format("s3tables") + bad
        with pytest.raises((RuntimeErrorWithHint, UsageError)):
            s3tables.describe(parse_arn(arn), 9297, arn)


def test_s3tables_apply_creates_what_is_missing_and_leaves_the_rest(monkeypatch, tmp_path):
    f = S3Tables([bucket("lake")], {LAKE: ["sales"]}, [(LAKE, "sales", "orders")])
    rows = apply_seed(s3tables, monkeypatch, tmp_path, TABLES, f)
    assert [r[:3] for r in rows] == [
        ["s3 table bucket", "lake", "unchanged"],
        ["namespace", "lake/sales", "unchanged"],
        ["iceberg table", "lake/sales/orders", "unchanged"],
        ["iceberg table", "lake/sales/refunds", "created"],
        ["namespace", "lake/empty", "created"],
        ["s3 table bucket", "other-lake", "created"],
    ]
    assert f.asked("create_table")[0]["format"] == "ICEBERG" and not f.asked("create_table_bucket")[1:]
    again = apply_seed(s3tables, monkeypatch, tmp_path, TABLES, f)
    assert {r[2] for r in again} == {"unchanged"}
    assert len(f.asked("create_table")) == 1 and len(f.asked("create_namespace")) == 1


def test_s3tables_apply_reports_a_failure_and_goes_on(monkeypatch, tmp_path):
    f = S3Tables(create_table_bucket=boom("name taken"))
    rows = apply_seed(s3tables, monkeypatch, tmp_path, TABLES, f)
    assert [r[2:] for r in rows] == [["failed", "name taken"]] * 2  # no namespace of a failed bucket is tried
    f = S3Tables([bucket("lake")], create_table=boom("no"), create_namespace=boom("ns"))
    rows = apply_seed(s3tables, monkeypatch, tmp_path, TABLES, f)
    assert [r[:3] for r in rows] == [
        ["s3 table bucket", "lake", "unchanged"],
        ["namespace", "lake/sales", "failed"],
        ["namespace", "lake/empty", "failed"],
        ["s3 table bucket", "other-lake", "created"],
    ]
    f = S3Tables([bucket("lake")], {LAKE: ["sales", "empty"]}, create_table=boom("no"))
    assert [r[2] for r in apply_seed(s3tables, monkeypatch, tmp_path, TABLES, f)][2:4] == ["failed", "failed"]


def test_s3tables_validation(tmp_path):
    text = (
        "table_buckets:\n  - {name: Lake_1}\n  - {name: lake, namespaces: [{name: Sales, tables: [{name: a, format: PARQUET}, {name: a}]}, {name: x, tables: 1}]}\n"
        "  - {name: lake}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  table_buckets[0].name: must be 3-63 characters: lowercase letters, digits and hyphens",
        "seed.yaml:3  table_buckets[1].namespaces[0].name: must be lowercase letters, digits and underscores (1-255 characters)",
        "seed.yaml:3  table_buckets[1].namespaces[0].tables[0].format: must be ICEBERG",
        "seed.yaml:3  table_buckets[1].namespaces[0].tables[1].name: duplicate name 'a' (also at table_buckets[1].namespaces[0].tables[0])",
        "seed.yaml:3  table_buckets[1].namespaces[1].tables: must be a list of tables",
        "seed.yaml:4  table_buckets[2].name: duplicate name 'lake' (also at table_buckets[1])",
    ]


def test_s3tables_export_and_import_keep_names_and_never_data(monkeypatch, tmp_path):
    from awsemu import realaccount

    f = S3Tables(
        [bucket("lake"), bucket("aws-s3", "aws"), bucket("bare")],
        {LAKE: ["sales", "empty"]},
        [(LAKE, "sales", "orders"), (LAKE, "sales", "refunds")],
    )
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f)
    want = [
        {
            "name": "lake",
            "namespaces": [{"name": "sales", "tables": [{"name": "orders"}, {"name": "refunds"}]}, {"name": "empty"}],
        },
        {"name": "bare"},
    ]
    assert s3tables.export(9297, export_opts()) == want
    assert s3tables.seed_import(object(), import_opts()) == want
    assert not {"get_table", "get_table_metadata_location"} & {op for op, _ in f.calls}
    seed.load_text(json.dumps({"version": 1, "table_buckets": want}), "seed.json", tmp_path)


# --------------------------------------------------------------------------- S3 Vectors


def index(bucket_name, name, dimension=3, distance="cosine", data_type="float32"):
    return {
        "vectorBucketName": bucket_name,
        "indexName": name,
        "indexArn": f"{ACCOUNT.format('s3vectors')}bucket/{bucket_name}/index/{name}",
        "creationTime": WHEN,
        "dataType": data_type,
        "dimension": dimension,
        "distanceMetric": distance,
    }


class S3Vectors(Checked):
    service = "s3vectors"

    def __init__(self, buckets=(), indexes=(), **more):
        self.buckets = list(buckets)
        self.indexes = list(indexes)

        def create_index(vectorBucketName, indexName, dataType, dimension, distanceMetric):
            self.indexes.append(index(vectorBucketName, indexName, dimension, distanceMetric, dataType))
            return {"indexArn": self.indexes[-1]["indexArn"]}

        def get_index(vectorBucketName, indexName):
            (found,) = [
                i for i in self.indexes if (i["vectorBucketName"], i["indexName"]) == (vectorBucketName, indexName)
            ]
            return {"index": found}

        def create_bucket(vectorBucketName):
            self.buckets.append(vectorBucketName)
            return {}

        def get_bucket(vectorBucketName):
            return {
                "vectorBucket": {
                    "vectorBucketName": vectorBucketName,
                    "vectorBucketArn": f"{ACCOUNT.format('s3vectors')}bucket/{vectorBucketName}",
                    "creationTime": WHEN,
                }
            }

        super().__init__(
            **{
                "list_vector_buckets": lambda **kw: {
                    "vectorBuckets": [
                        {
                            "vectorBucketName": b,
                            "vectorBucketArn": f"{ACCOUNT.format('s3vectors')}bucket/{b}",
                            "creationTime": WHEN,
                        }
                        for b in self.buckets
                    ]
                },
                "create_vector_bucket": create_bucket,
                "get_vector_bucket": get_bucket,
                "list_indexes": lambda vectorBucketName, **kw: {
                    "indexes": [
                        {k: i[k] for k in ("vectorBucketName", "indexName", "indexArn", "creationTime")}
                        for i in self.indexes
                        if i["vectorBucketName"] == vectorBucketName
                    ]
                },
                "get_index": get_index,
                "create_index": create_index,
                **more,
            }
        )


VECTORS = (
    "vector_buckets:\n  - name: embeddings\n    indexes:\n"
    "      - {name: docs, dimension: 3, distance: cosine}\n      - {name: images, dimension: 2, distance: euclidean, data_type: float32}\n"
    "  - {name: spare}\n"
)


def test_s3vectors_details_and_describe(monkeypatch):
    f = S3Vectors(["embeddings"], [index("embeddings", "docs")])
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    assert s3vectors.names(f) == ["embeddings"]
    found = s3vectors.details(9297, "embeddings")
    assert found["VectorBucket"]["vectorBucketName"] == "embeddings" and found["Indexes"][0]["dimension"] == 3
    base = ACCOUNT.format("s3vectors") + "bucket/embeddings"
    assert s3vectors.describe(parse_arn(base), 9297, base)["Indexes"][0]["indexName"] == "docs"
    assert s3vectors.describe(parse_arn(base + "/index/docs"), 9297, "x")["distanceMetric"] == "cosine"
    with pytest.raises(RuntimeErrorWithHint, match="no vector bucket 'nope'"):
        s3vectors.details(9297, "nope")
    for bad in ("other/x", "bucket/embeddings/thing/x", "bucket/embeddings/index/"):
        with pytest.raises(UsageError):
            s3vectors.describe(parse_arn(ACCOUNT.format("s3vectors") + bad), 9297, "x")


def test_s3vectors_apply_creates_what_is_missing_and_leaves_the_rest(monkeypatch, tmp_path):
    f = S3Vectors(["embeddings"], [index("embeddings", "docs")])
    rows = apply_seed(s3vectors, monkeypatch, tmp_path, VECTORS, f)
    assert [r[:3] for r in rows] == [
        ["vector bucket", "embeddings", "unchanged"],
        ["vector index", "embeddings/docs", "unchanged"],
        ["vector index", "embeddings/images", "created"],
        ["vector bucket", "spare", "created"],
    ]
    assert f.asked("create_index") == [
        {
            "vectorBucketName": "embeddings",
            "indexName": "images",
            "dataType": "float32",
            "dimension": 2,
            "distanceMetric": "euclidean",
        }
    ]
    assert {r[2] for r in apply_seed(s3vectors, monkeypatch, tmp_path, VECTORS, f)} == {"unchanged"}
    assert len(f.asked("create_index")) == 1


@pytest.mark.parametrize(
    "have, said",
    [
        (index("embeddings", "docs", 4), "dimension 4 and cosine"),
        (index("embeddings", "docs", 3, "euclidean"), "dimension 3 and euclidean"),
    ],
)
def test_s3vectors_apply_fails_for_an_index_that_differs(monkeypatch, tmp_path, have, said):
    f = S3Vectors(["embeddings"], [have])
    rows = apply_seed(
        s3vectors,
        monkeypatch,
        tmp_path,
        "vector_buckets:\n  - {name: embeddings, indexes: [{name: docs, dimension: 3}]}\n",
        f,
    )
    assert rows[1][2] == "failed" and said in rows[1][3] and "can't be changed" in rows[1][3]
    assert not f.asked("create_index")


def test_s3vectors_apply_reports_a_failure_and_goes_on(monkeypatch, tmp_path):
    f = S3Vectors(create_vector_bucket=boom("exists elsewhere"))
    rows = apply_seed(s3vectors, monkeypatch, tmp_path, VECTORS, f)
    assert [r[2:] for r in rows] == [["failed", "exists elsewhere"]] * 2
    f = S3Vectors(["embeddings"], create_index=boom("no"))
    rows = apply_seed(s3vectors, monkeypatch, tmp_path, VECTORS, f)
    assert [r[2] for r in rows] == ["unchanged", "failed", "failed", "created"]


def test_s3vectors_validation(tmp_path):
    text = (
        "vector_buckets:\n  - {name: Embeddings}\n  - name: ok-bucket\n    indexes:\n"
        "      - {name: a, dimension: 0}\n      - {name: docs, dimension: 5000, distance: manhattan, data_type: int8}\n"
        "      - {name: docs, dimension: 2}\n      - {name: nodim}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  vector_buckets[0].name: must be 3-63 characters: lowercase letters, digits and hyphens",
        "seed.yaml:5  vector_buckets[1].indexes[0].name: must be 3-63 characters: lowercase letters, digits, hyphens and dots",
        "seed.yaml:5  vector_buckets[1].indexes[0].dimension: must be a whole number from 1 to 4096",
        "seed.yaml:6  vector_buckets[1].indexes[1].dimension: must be a whole number from 1 to 4096",
        "seed.yaml:6  vector_buckets[1].indexes[1].distance: must be one of cosine, euclidean",
        "seed.yaml:6  vector_buckets[1].indexes[1].data_type: must be float32",
        "seed.yaml:7  vector_buckets[1].indexes[2].name: duplicate name 'docs' (also at vector_buckets[1].indexes[1])",
        "seed.yaml:8  vector_buckets[1].indexes[3]: 'dimension' is required: a whole number from 1 to 4096",
    ]


def test_s3vectors_export_and_import_keep_indexes_and_never_vectors(monkeypatch, tmp_path):
    from awsemu import realaccount

    f = S3Vectors(["embeddings", "spare"], [index("embeddings", "docs"), index("embeddings", "images", 2, "euclidean")])
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f)
    want = [
        {
            "name": "embeddings",
            "indexes": [
                {"name": "docs", "dimension": 3, "distance": "cosine", "data_type": "float32"},
                {"name": "images", "dimension": 2, "distance": "euclidean", "data_type": "float32"},
            ],
        },
        {"name": "spare"},
    ]
    assert s3vectors.export(9297, export_opts()) == want
    assert s3vectors.seed_import(object(), import_opts()) == want
    assert not {"list_vectors", "get_vectors", "query_vectors"} & {op for op, _ in f.calls}
    seed.load_text(json.dumps({"version": 1, "vector_buckets": want}), "seed.json", tmp_path)


# --------------------------------------------------------------------------- botocore


def test_every_operation_awsemu_calls_exists_in_botocore_with_those_arguments(monkeypatch, tmp_path):
    from botocore import xform_name

    lake = S3Tables([bucket("lake")], {LAKE: ["sales"]}, [(LAKE, "sales", "orders")])
    fakes = {
        "xray": XRay([rule("health", 50, 0.0, 0)]),
        "s3tables": lake,
        "s3vectors": S3Vectors(["embeddings"], [index("embeddings", "docs")]),
    }
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: fakes[service])
    monkeypatch.setattr("awsemu.realaccount.client", lambda sess, service: fakes[service])
    text = (
        RULES.replace("priority: 50", "priority: 51")
        + TABLES
        + VECTORS.replace("dimension: 3", "dimension: 4").replace("name: spare", "name: spare2")
    )
    s = seed_of(text, tmp_path)
    for module in (xray, s3tables, s3vectors):
        module.apply(s, 9297, Report())
        module.export(9297, export_opts())
        module.seed_import(object(), import_opts())
        module.names(fakes[module.SERVICE.name])
    xray.details(9297, "rule:health")
    xray.details(9297, "Default")
    s3tables.details(9297, "lake")
    s3tables.describe(parse_arn(f"{LAKE}/table/t-orders"), 9297, f"{LAKE}/table/t-orders")
    s3vectors.details(9297, "embeddings")
    s3vectors.describe(parse_arn(f"{ACCOUNT.format('s3vectors')}bucket/embeddings/index/docs"), 9297, "x")
    for service, f in fakes.items():
        model = botocore_session.get_service_model(service)
        ops = {xform_name(n): n for n in model.operation_names}
        client = botocore_session.create_client(
            service, region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b"
        )
        for name, kwargs in f.calls:
            assert name in ops, f"{service} has no operation {name}"
            assert set(kwargs) <= set(model.operation_model(ops[name]).input_shape.members)
        assert all(client.can_paginate(op) for op in f.paged)
    assert {"create_sampling_rule", "update_sampling_rule"} <= {n for n, _ in fakes["xray"].calls}
    assert {"create_table_bucket", "create_namespace", "create_table", "get_table"} <= {n for n, _ in lake.calls}
    assert {"create_vector_bucket", "create_index", "get_index"} <= {n for n, _ in fakes["s3vectors"].calls}
