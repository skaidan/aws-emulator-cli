"""``awsemu kms`` and the ``kms_keys`` seed section, with a fake KMS client."""

import json

import pytest

from awsemu import seed
from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.commands import kms as cmd
from awsemu.errors import UsageError
from awsemu.seeding import Report
from awsemu.services import kms as svc
from tests.test_services import FakeClient, patch_client

DEFAULT_POLICY = {"Version": "2012-10-17", "Statement": [{"Sid": "Enable IAM User Permissions", "Effect": "Allow"}]}
CUSTOM_POLICY = {"Version": "2012-10-17", "Statement": [{"Sid": "Mine", "Effect": "Allow", "Action": "kms:*"}]}

META = {
    "k1": {
        "KeyId": "k1",
        "KeyManager": "CUSTOMER",
        "KeyState": "Enabled",
        "KeySpec": "SYMMETRIC_DEFAULT",
        "KeyUsage": "ENCRYPT_DECRYPT",
        "Description": "App data",
    },
    "k2": {
        "KeyId": "k2",
        "KeyManager": "CUSTOMER",
        "KeyState": "Enabled",
        "KeySpec": "RSA_2048",
        "KeyUsage": "SIGN_VERIFY",
    },
    "k3": {
        "KeyId": "k3",
        "KeyManager": "AWS",
        "KeyState": "Enabled",
        "KeySpec": "SYMMETRIC_DEFAULT",
        "KeyUsage": "ENCRYPT_DECRYPT",
    },
    "k4": {
        "KeyId": "k4",
        "KeyManager": "CUSTOMER",
        "KeyState": "PendingDeletion",
        "KeySpec": "SYMMETRIC_DEFAULT",
        "KeyUsage": "ENCRYPT_DECRYPT",
    },
}
ALIASES = [
    {"AliasName": "alias/my-app", "TargetKeyId": "k1"},
    {"AliasName": "alias/app-old", "TargetKeyId": "k1"},
    {"AliasName": "alias/aws/s3", "TargetKeyId": "k3"},
    {"AliasName": "alias/dead", "TargetKeyId": "k4"},
    {"AliasName": "alias/orphan"},  # an alias with no target
]


def fake(keys=("k1", "k2", "k3", "k4"), aliases=ALIASES, policies=None, **more):
    by_alias = {a["AliasName"]: a.get("TargetKeyId") for a in aliases}
    policies = {"k1": CUSTOM_POLICY, "k2": DEFAULT_POLICY, **(policies or {})}
    return FakeClient(
        **{
            "list_keys": {"Keys": [{"KeyId": k} for k in keys]},
            "list_aliases": lambda **kw: {
                "Aliases": [a for a in aliases if kw.get("KeyId") in (None, a.get("TargetKeyId"))]
            },
            "describe_key": lambda **kw: {"KeyMetadata": META[by_alias.get(kw["KeyId"], kw["KeyId"])]},
            "get_key_policy": lambda **kw: {"Policy": json.dumps(policies[kw["KeyId"]])},
            "create_key": {"KeyMetadata": {"KeyId": "new"}},
            **more,
        }
    )


def call(f, op):
    return [kw for name, kw in f.calls if name == op]


@pytest.fixture
def kms(monkeypatch, running):
    f = fake()
    patch_client(monkeypatch, cmd, f)
    return f


# --------------------------------------------------------------------------- ls and the registry hooks


def test_ls_skips_aws_managed_and_deleted_keys(runner, kms):
    out = runner.invoke(cli, ["kms", "ls"]).output
    assert "alias/my-app, alias/app-old" not in out  # sorted
    assert "alias/app-old, alias/my-app" in out and "RSA_2048" in out and "App data" in out
    assert "alias/aws" not in out and "k3" not in out and "k4" not in out


def test_ls_json(runner, kms):
    data = json.loads(runner.invoke(cli, ["kms", "ls", "--json"]).output)
    assert data == [
        {
            "keyId": "k1",
            "aliases": ["alias/app-old", "alias/my-app"],
            "keySpec": "SYMMETRIC_DEFAULT",
            "keyUsage": "ENCRYPT_DECRYPT",
            "keyState": "Enabled",
            "description": "App data",
        },
        {
            "keyId": "k2",
            "aliases": [],
            "keySpec": "RSA_2048",
            "keyUsage": "SIGN_VERIFY",
            "keyState": "Enabled",
            "description": "",
        },
    ]


def test_ls_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, fake(keys=()))
    assert "No KMS keys" in runner.invoke(cli, ["kms", "ls"]).output


def test_names_use_the_first_alias_or_the_key_id():
    assert svc.names(fake()) == ["alias/app-old", "k2"]


def test_details_and_describe(monkeypatch):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: fake())
    data = svc.details(9297, "alias/my-app")
    assert data["KeyMetadata"]["KeyId"] == "k1" and data["Aliases"] == ["alias/my-app", "alias/app-old"]
    arn = "arn:aws:kms:us-east-1:000000000000:key/k1"
    assert svc.describe(parse_arn(arn), 9297, arn)["KeyMetadata"]["KeyId"] == "k1"
    arn = "arn:aws:kms:us-east-1:000000000000:alias/my-app"
    assert svc.describe(parse_arn(arn), 9297, arn)["KeyMetadata"]["KeyId"] == "k1"
    with pytest.raises(UsageError):
        arn = "arn:aws:kms:us-east-1:000000000000:grant/x"
        svc.describe(parse_arn(arn), 9297, arn)


# --------------------------------------------------------------------------- seeds


def seed_of(text, tmp_path):
    return seed.load_text(text, "seed.yaml", tmp_path)


def apply_seed(monkeypatch, tmp_path, text, f):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    report = Report()
    svc.apply(seed_of(text, tmp_path), 9297, report)
    return report.rows


def test_apply_creates_the_key_and_every_alias(monkeypatch, tmp_path):
    f = fake()
    text = (
        "kms_keys:\n  - aliases: [alias/new, alias/new-too]\n    description: Hi\n    key_spec: RSA_2048\n"
        "    key_usage: SIGN_VERIFY\n    policy: {Version: '2012-10-17', Statement: []}\n"
    )
    rows = apply_seed(monkeypatch, tmp_path, text, f)
    assert rows == [["kms key", "alias/new", "created", ""]]
    made = call(f, "create_key")[0]
    assert made["KeySpec"] == "RSA_2048" and made["KeyUsage"] == "SIGN_VERIFY" and made["Description"] == "Hi"
    assert json.loads(made["Policy"]) == {"Version": "2012-10-17", "Statement": []}
    assert call(f, "create_alias") == [
        {"AliasName": "alias/new", "TargetKeyId": "new"},
        {"AliasName": "alias/new-too", "TargetKeyId": "new"},
    ]


def test_apply_defaults_and_no_policy_unless_given(monkeypatch, tmp_path):
    f = fake()
    apply_seed(monkeypatch, tmp_path, "kms_keys:\n  - aliases: [alias/plain]\n", f)
    assert call(f, "create_key") == [{"KeySpec": "SYMMETRIC_DEFAULT", "KeyUsage": "ENCRYPT_DECRYPT"}]


def test_apply_unchanged(monkeypatch, tmp_path):
    f = fake()
    text = "kms_keys:\n  - aliases: [alias/my-app, alias/app-old]\n    description: App data\n"
    text += "    policy: " + json.dumps(CUSTOM_POLICY) + "\n"
    assert apply_seed(monkeypatch, tmp_path, text, f) == [["kms key", "alias/my-app", "unchanged", ""]]
    assert [n for n, _ in f.calls if n.startswith(("create_", "put_", "update_"))] == []


def test_apply_updates_description_policy_and_adds_an_alias(monkeypatch, tmp_path):
    f = fake()
    text = "kms_keys:\n  - aliases: [alias/my-app, alias/extra]\n    description: New\n"
    text += "    policy: {Version: '2012-10-17', Statement: []}\n"
    assert apply_seed(monkeypatch, tmp_path, text, f) == [["kms key", "alias/my-app", "updated", ""]]
    assert call(f, "update_key_description") == [{"KeyId": "k1", "Description": "New"}]
    put = call(f, "put_key_policy")[0]
    assert put["KeyId"] == "k1" and put["PolicyName"] == "default" and json.loads(put["Policy"])["Statement"] == []
    assert call(f, "create_alias") == [{"AliasName": "alias/extra", "TargetKeyId": "k1"}]
    assert call(f, "create_key") == []


def test_apply_spec_mismatch_fails_and_the_others_go_on(monkeypatch, tmp_path):
    f = fake()
    text = "kms_keys:\n  - {aliases: [alias/my-app], key_spec: RSA_2048}\n  - {aliases: [alias/fine]}\n"
    rows = apply_seed(monkeypatch, tmp_path, text, f)
    assert rows[0][:3] == ["kms key", "alias/my-app", "failed"]
    assert "can't change key_spec/key_usage" in rows[0][3]
    assert rows[1] == ["kms key", "alias/fine", "created", ""]


def test_apply_extra_alias_of_another_key_fails_before_creating(monkeypatch, tmp_path):
    f = fake()
    rows = apply_seed(monkeypatch, tmp_path, "kms_keys:\n  - aliases: [alias/fresh, alias/my-app]\n", f)
    assert rows[0][2] == "failed" and "already an alias of another key" in rows[0][3]
    assert call(f, "create_key") == []


def test_apply_reports_aws_errors(monkeypatch, tmp_path):
    def refuse(**kw):
        raise RuntimeError("boom")

    f = fake(create_key=refuse)
    assert apply_seed(monkeypatch, tmp_path, "kms_keys:\n  - aliases: [alias/x]\n", f) == [
        ["kms key", "alias/x", "failed", "boom"]
    ]


# --------------------------------------------------------------------------- validation


def problems(text, tmp_path):
    with pytest.raises(seed.SeedError) as info:
        seed_of(text, tmp_path)
    return [p.format("seed.yaml") for p in info.value.problems]


def test_validation(tmp_path):
    text = (
        "kms_keys:\n"
        "  - {description: x}\n"
        "  - {aliases: []}\n"
        "  - {aliases: [my-app, 'alias/', alias/aws/s3, 5]}\n"
        "  - {aliases: [alias/a, alias/a], description: 3, key_spec: [x], key_usage: 1, policy: nope}\n"
        "  - {aliases: alias/b, size: 2}\n"
        "  - {aliases: [alias/a]}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  kms_keys[0]: 'aliases' is required: a list like [alias/my-app]",
        "seed.yaml:3  kms_keys[1]: 'aliases' is required: a list like [alias/my-app]",
        "seed.yaml:4  kms_keys[2].aliases[0]: must be an alias like alias/my-app",
        "seed.yaml:4  kms_keys[2].aliases[1]: must be an alias like alias/my-app",
        "seed.yaml:4  kms_keys[2].aliases[2]: alias/aws/ is reserved for AWS-managed keys",
        "seed.yaml:4  kms_keys[2].aliases[3]: must be an alias like alias/my-app",
        "seed.yaml:5  kms_keys[3].aliases[1]: duplicate alias 'alias/a' (also at kms_keys[3].aliases[0])",
        "seed.yaml:5  kms_keys[3].description: must be text",
        "seed.yaml:5  kms_keys[3].key_spec: must be text",
        "seed.yaml:5  kms_keys[3].key_usage: must be text",
        "seed.yaml:5  kms_keys[3].policy: must be a mapping (the key policy)",
        "seed.yaml:6  kms_keys[4].size: unknown field (allowed: aliases, description, key_spec, key_usage, policy)",
        "seed.yaml:6  kms_keys[4].aliases: must be a list of aliases",
        "seed.yaml:7  kms_keys[5].aliases[0]: duplicate alias 'alias/a' (also at kms_keys[3].aliases[0])",
    ]


# --------------------------------------------------------------------------- export and import


def test_default_policy_is_one_enable_iam_statement():
    assert svc.is_default_policy(DEFAULT_POLICY)
    assert svc.is_default_policy({"Statement": {"Sid": "Enable IAM User Permissions"}})
    assert not svc.is_default_policy(CUSTOM_POLICY)
    two = {"Statement": [*DEFAULT_POLICY["Statement"], *CUSTOM_POLICY["Statement"]]}
    assert not svc.is_default_policy(two)
    assert not svc.is_default_policy({"Statement": []})
    assert not svc.is_default_policy("nope")


def test_export_keeps_what_isnt_the_default(monkeypatch):
    f = fake(aliases=[*ALIASES, {"AliasName": "alias/rsa", "TargetKeyId": "k2"}])
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    opts = seed.ExportOptions(None, None, True)  # type: ignore[arg-type]
    assert svc.export(9297, opts) == [
        {"aliases": ["alias/app-old", "alias/my-app"], "description": "App data", "policy": CUSTOM_POLICY},
        {"aliases": ["alias/rsa"], "key_spec": "RSA_2048", "key_usage": "SIGN_VERIFY"},
    ]
    assert opts.notes == []


def test_export_notes_the_keys_without_an_alias(monkeypatch):
    f = fake()
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    opts = seed.ExportOptions(None, None, True)  # type: ignore[arg-type]
    assert svc.export(9297, opts) == [
        {"aliases": ["alias/app-old", "alias/my-app"], "description": "App data", "policy": CUSTOM_POLICY}
    ]
    assert opts.notes == ["skipped 1 KMS key(s) without an alias (a seed names a key by its alias)"]
    assert {name for name, _ in f.calls} <= {"describe_key", "get_key_policy"}  # never key material


def test_export_round_trips_through_the_seed_format(monkeypatch, tmp_path):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: fake())
    opts = seed.ExportOptions(None, None, True)  # type: ignore[arg-type]
    entries = svc.export(9297, opts)
    seed.load_text(json.dumps({"version": 1, "kms_keys": entries}), "seed.json", tmp_path)


def test_import_reads_a_real_account_and_localizes_policies(monkeypatch):
    from awsemu import realaccount

    policy = {"Statement": [{"Sid": "Mine", "Principal": {"AWS": "arn:aws:iam::123456789012:role/app"}}]}
    f = fake(policies={"k1": policy})
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f)
    opts = seed.ImportOptions(region="eu-west-1", account="123456789012", data={})
    out = svc.seed_import(object(), opts)
    assert out[0]["aliases"] == ["alias/app-old", "alias/my-app"]
    assert out[0]["policy"]["Statement"][0]["Principal"]["AWS"] == "arn:aws:iam::000000000000:role/app"
    assert opts.notes[-1] == "1 KMS key(s): key material isn't copied, local keys are new"
    assert any("without an alias" in n for n in opts.notes)
