"""``awsemu appconfig`` and the ``appconfig`` seed section, with a small stateful fake AppConfig."""

import io
import json

import pytest

from awsemu import seed
from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.commands import appconfig as cmd
from awsemu.errors import UsageError
from awsemu.seeding import Report
from awsemu.services import appconfig as svc
from tests.test_services import FakeClient, FakePaginator, patch_client


class FakeAppConfig:
    """Applications, environments, hosted profiles and deployments, kept in dicts."""

    def __init__(self, deployment_state="COMPLETE"):
        self.n = 0
        self.apps, self.envs, self.profs, self.versions, self.deps, self.strategies = [], [], [], [], [], []
        self.calls = []
        self.deployment_state = deployment_state

    def id(self):
        self.n += 1
        return f"id{self.n}"

    def get_paginator(self, op):
        items = {
            "list_applications": lambda **kw: self.apps,
            "list_environments": lambda ApplicationId: [e for e in self.envs if e["ApplicationId"] == ApplicationId],
            "list_configuration_profiles": lambda ApplicationId: [
                p for p in self.profs if p["ApplicationId"] == ApplicationId
            ],
            "list_hosted_configuration_versions": lambda ApplicationId, ConfigurationProfileId: [
                {"VersionNumber": v["VersionNumber"]} for v in self.versions if v["profile"] == ConfigurationProfileId
            ],
            "list_deployment_strategies": lambda **kw: self.strategies,
            "list_deployments": lambda ApplicationId, EnvironmentId: [  # AWS's summaries: no profile id
                {
                    **{k: v for k, v in d.items() if k != "ConfigurationProfileId"},
                    "ConfigurationName": next(p["Name"] for p in self.profs if p["Id"] == d["ConfigurationProfileId"]),
                }
                for d in self.deps
                if d["EnvironmentId"] == EnvironmentId
            ],
        }[op]
        return FakePaginator(lambda **kw: {"Items": items(**kw)})

    def create_application(self, **kw):
        self.calls.append(("create_application", kw))
        self.apps.append({"Id": self.id(), **kw})
        return self.apps[-1]

    def update_application(self, **kw):
        self.calls.append(("update_application", kw))
        next(a for a in self.apps if a["Id"] == kw["ApplicationId"])["Description"] = kw["Description"]

    def create_environment(self, **kw):
        self.calls.append(("create_environment", kw))
        self.envs.append({"Id": self.id(), **kw})
        return self.envs[-1]

    def create_configuration_profile(self, **kw):
        self.calls.append(("create_configuration_profile", kw))
        self.profs.append({"Id": self.id(), **kw})
        return self.profs[-1]

    def create_hosted_configuration_version(self, **kw):
        self.calls.append(("create_hosted_configuration_version", kw))
        number = 1 + sum(v["profile"] == kw["ConfigurationProfileId"] for v in self.versions)
        self.versions.append(
            {
                "profile": kw["ConfigurationProfileId"],
                "VersionNumber": number,
                "body": kw["Content"],
                "type": kw["ContentType"],
            }
        )
        return {"VersionNumber": number}

    def get_hosted_configuration_version(self, ConfigurationProfileId, VersionNumber, **kw):
        v = next(
            v for v in self.versions if v["profile"] == ConfigurationProfileId and v["VersionNumber"] == VersionNumber
        )
        return {"Content": io.BytesIO(v["body"]), "ContentType": v["type"], "VersionNumber": VersionNumber}

    def create_deployment_strategy(self, **kw):
        self.calls.append(("create_deployment_strategy", kw))
        self.strategies.append({"Id": self.id(), **kw})
        return self.strategies[-1]

    def start_deployment(self, **kw):
        self.calls.append(("start_deployment", kw))
        self.deps.append(
            {
                "DeploymentNumber": len(self.deps) + 1,
                "EnvironmentId": kw["EnvironmentId"],
                "ConfigurationProfileId": kw["ConfigurationProfileId"],
                "ConfigurationVersion": kw["ConfigurationVersion"],
                "State": self.deployment_state,
            }
        )
        return self.deps[-1]

    def get_deployment(self, DeploymentNumber, **kw):
        return {"State": self.deps[DeploymentNumber - 1]["State"]}

    def get_environment(self, **kw):
        return {"Id": kw["EnvironmentId"], "ResponseMetadata": {}}

    def get_configuration_profile(self, **kw):
        return {"Id": kw["ConfigurationProfileId"], "ResponseMetadata": {}}


def made(fake, op):
    return [kw for name, kw in fake.calls if name == op]


def seed_of(text, tmp_path):
    return seed.load_text(text, "seed.yaml", tmp_path)


def apply_seed(monkeypatch, tmp_path, text, f):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    report = Report()
    svc.apply(seed_of(text, tmp_path), 9297, report)
    return report.rows


SHOP = (
    "appconfig:\n  - name: shop\n    environments: [dev, prod]\n    profiles:\n      - {name: flags, content: {a: 1}}\n"
)


# --------------------------------------------------------------------------- ls and the registry hooks


@pytest.fixture
def populated(monkeypatch, tmp_path):
    f = FakeAppConfig()
    apply_seed(monkeypatch, tmp_path, SHOP + "      - {name: motd, content: hello}\n", f)
    return f


def test_ls_and_json(runner, monkeypatch, running, populated):
    patch_client(monkeypatch, cmd, populated)
    out = runner.invoke(cli, ["appconfig", "ls"]).output
    assert "shop" in out and "dev, prod" in out and "flags, motd" in out
    data = json.loads(runner.invoke(cli, ["appconfig", "ls", "--json"]).output)
    assert data == [{"name": "shop", "environments": ["dev", "prod"], "profiles": ["flags", "motd"]}]


def test_ls_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, FakeAppConfig())
    assert "No AppConfig applications" in runner.invoke(cli, ["appconfig", "ls"]).output


def test_names_details_and_describe(monkeypatch, populated):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: populated)
    assert svc.names(populated) == ["shop"]
    data = svc.details(9297, "shop")
    assert [e["Name"] for e in data["Environments"]] == ["dev", "prod"] and len(data["ConfigurationProfiles"]) == 2
    app_id = data["Id"]
    arn = f"arn:aws:appconfig:us-east-1:000000000000:application/{app_id}"
    assert svc.describe(parse_arn(arn), 9297, arn)["Name"] == "shop"
    arn = f"arn:aws:appconfig:us-east-1:000000000000:application/{app_id}/environment/e1"
    assert svc.describe(parse_arn(arn), 9297, arn)["Id"] == "e1"
    arn = f"arn:aws:appconfig:us-east-1:000000000000:application/{app_id}/configurationprofile/p1"
    assert svc.describe(parse_arn(arn), 9297, arn)["Id"] == "p1"
    with pytest.raises(UsageError):
        svc.details(9297, "nope")
    with pytest.raises(UsageError):
        arn = "arn:aws:appconfig:us-east-1:000000000000:deploymentstrategy/x"
        svc.describe(parse_arn(arn), 9297, arn)


# --------------------------------------------------------------------------- get


def data_plane(content=b'{"a": 1}', ctype="application/json", error=None):
    def start(**kw):
        if error:
            raise error
        return {"InitialConfigurationToken": "t"}

    return FakeClient(
        start_configuration_session=start,
        get_latest_configuration={"Configuration": io.BytesIO(content), "ContentType": ctype},
    )


def test_get_prints_json_formatted_and_text_raw(runner, monkeypatch, running):
    f = data_plane()
    patch_client(monkeypatch, cmd, f)
    assert runner.invoke(cli, ["appconfig", "get", "shop", "dev", "flags"]).output == '{\n  "a": 1\n}\n'
    assert f.calls[0] == (
        "start_configuration_session",
        {"ApplicationIdentifier": "shop", "EnvironmentIdentifier": "dev", "ConfigurationProfileIdentifier": "flags"},
    )
    patch_client(monkeypatch, cmd, data_plane(b"hello\n", "text/plain"))
    assert runner.invoke(cli, ["appconfig", "get", "shop", "dev", "motd"]).output == "hello\n\n"


def test_get_json(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, data_plane())
    out = json.loads(runner.invoke(cli, ["appconfig", "get", "shop", "dev", "flags", "--json"]).output)
    assert out == {
        "application": "shop",
        "environment": "dev",
        "profile": "flags",
        "contentType": "application/json",
        "content": {"a": 1},
    }
    patch_client(monkeypatch, cmd, data_plane(b"hi", "text/plain"))
    assert (
        json.loads(runner.invoke(cli, ["appconfig", "get", "shop", "dev", "motd", "--json"]).output)["content"] == "hi"
    )


def test_get_with_nothing_deployed_says_so(runner, monkeypatch, running):
    from botocore.exceptions import ClientError

    error = ClientError({"Error": {"Code": "ResourceNotFoundException", "Message": "Deployment not found"}}, "Start")
    patch_client(monkeypatch, cmd, data_plane(error=error))
    result = runner.invoke(cli, ["appconfig", "get", "shop", "dev", "flags"])
    assert result.exit_code != 0 and "isn't deployed yet" in result.output and "appconfig ls" in result.output


def test_get_other_errors_pass_through(monkeypatch):
    from botocore.exceptions import ClientError

    error = ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "Start")
    with pytest.raises(ClientError):
        svc.read(data_plane(error=error), "a", "e", "p")


# --------------------------------------------------------------------------- apply


def test_apply_creates_everything_and_deploys_to_every_environment(monkeypatch, tmp_path):
    f = FakeAppConfig()
    rows = apply_seed(monkeypatch, tmp_path, SHOP, f)
    assert rows == [["appconfig profile", "shop/flags", "created", "version 1, deployed to dev, prod"]]
    assert [e["Name"] for e in f.envs] == ["dev", "prod"]
    assert made(f, "create_configuration_profile")[0]["Type"] == "AWS.Freeform"
    assert made(f, "create_configuration_profile")[0]["LocationUri"] == "hosted"
    version = made(f, "create_hosted_configuration_version")[0]
    assert json.loads(version["Content"]) == {"a": 1} and version["ContentType"] == "application/json"
    strategy = made(f, "create_deployment_strategy")[0]
    assert strategy["Name"] == "awsemu-all-at-once" and strategy["DeploymentDurationInMinutes"] == 0
    assert strategy["FinalBakeTimeInMinutes"] == 0
    assert [d["ConfigurationVersion"] for d in made(f, "start_deployment")] == ["1", "1"]
    assert len(f.strategies) == 1  # one strategy for both deployments


def test_apply_again_changes_nothing(monkeypatch, tmp_path):
    f = FakeAppConfig()
    apply_seed(monkeypatch, tmp_path, SHOP, f)
    f.calls.clear()
    assert apply_seed(monkeypatch, tmp_path, SHOP, f) == [["appconfig profile", "shop/flags", "unchanged", ""]]
    assert [n for n, _ in f.calls if n.startswith(("create_", "update_", "start_"))] == []


def test_apply_new_content_makes_a_version_and_deploys_it(monkeypatch, tmp_path):
    f = FakeAppConfig()
    apply_seed(monkeypatch, tmp_path, SHOP, f)
    rows = apply_seed(monkeypatch, tmp_path, SHOP.replace("a: 1", "a: 2"), f)
    assert rows == [["appconfig profile", "shop/flags", "updated", "version 2, deployed to dev, prod"]]
    assert [d["ConfigurationVersion"] for d in made(f, "start_deployment")] == ["1", "1", "2", "2"]


def test_apply_a_new_environment_gets_the_current_version(monkeypatch, tmp_path):
    f = FakeAppConfig()
    apply_seed(monkeypatch, tmp_path, SHOP, f)
    rows = apply_seed(monkeypatch, tmp_path, SHOP.replace("[dev, prod]", "[dev, prod, qa]"), f)
    assert rows == [["appconfig profile", "shop/flags", "updated", "deployed to qa"]]
    assert len(made(f, "create_hosted_configuration_version")) == 1


def test_apply_text_content_and_content_type(monkeypatch, tmp_path):
    f = FakeAppConfig()
    text = (
        "appconfig:\n  - name: shop\n    environments: [dev]\n    profiles:\n"
        "      - {name: motd, content: hello}\n"
        "      - {name: yml, content: 'a: 1', content_type: application/x-yaml}\n"
    )
    apply_seed(monkeypatch, tmp_path, text, f)
    made_versions = made(f, "create_hosted_configuration_version")
    assert [(v["Content"], v["ContentType"]) for v in made_versions] == [
        (b"hello", "text/plain"),
        (b"a: 1", "application/x-yaml"),
    ]
    # a different content type is a different version, even with the same bytes
    rows = apply_seed(monkeypatch, tmp_path, text.replace("application/x-yaml", "text/yaml"), f)
    assert rows[1][2] == "updated" and rows[0][2] == "unchanged"


def test_apply_json_whitespace_and_feature_flag_stamps_are_not_changes(monkeypatch, tmp_path):
    f = FakeAppConfig()
    text = (
        "appconfig:\n  - name: shop\n    environments: [dev]\n    profiles:\n"
        "      - name: flags\n        type: AWS.AppConfig.FeatureFlags\n"
        "        content: {version: '1', flags: {f: {name: f}}, values: {f: {enabled: true}}}\n"
    )
    apply_seed(monkeypatch, tmp_path, text, f)
    assert made(f, "create_configuration_profile")[0]["Type"] == "AWS.AppConfig.FeatureFlags"
    stored = json.loads(f.versions[0]["body"])
    stored["flags"]["f"]["_createdAt"] = stored["values"]["f"]["_updatedAt"] = "2026-01-01T00:00:00Z"
    f.versions[0]["body"] = json.dumps(stored, indent=1).encode()  # what the emulator keeps
    assert apply_seed(monkeypatch, tmp_path, text, f) == [["appconfig profile", "shop/flags", "unchanged", ""]]


def test_apply_without_content_deploys_what_is_there_and_skips_empty_profiles(monkeypatch, tmp_path):
    f = FakeAppConfig()
    text = "appconfig:\n  - {name: shop, environments: [dev], profiles: [{name: empty}]}\n"
    assert apply_seed(monkeypatch, tmp_path, text, f) == [["appconfig profile", "shop/empty", "created", ""]]
    assert made(f, "start_deployment") == [] and made(f, "create_deployment_strategy") == []


def test_apply_an_application_without_profiles(monkeypatch, tmp_path):
    f = FakeAppConfig()
    text = "appconfig:\n  - {name: shop, description: Shop, environments: [dev]}\n"
    assert apply_seed(monkeypatch, tmp_path, text, f) == [["appconfig application", "shop", "updated", ""]]
    assert made(f, "create_application") == [{"Name": "shop", "Description": "Shop"}]
    assert apply_seed(monkeypatch, tmp_path, text, f) == [["appconfig application", "shop", "unchanged", ""]]
    apply_seed(monkeypatch, tmp_path, text.replace("Shop,", "The shop,"), f)
    assert made(f, "update_application")[0]["Description"] == "The shop"


def test_apply_a_changed_profile_type_fails(monkeypatch, tmp_path):
    f = FakeAppConfig()
    apply_seed(monkeypatch, tmp_path, SHOP, f)
    rows = apply_seed(monkeypatch, tmp_path, SHOP.replace("content:", "type: AWS.AppConfig.FeatureFlags, content:"), f)
    assert rows[0][:3] == ["appconfig profile", "shop/flags", "failed"] and "can't change it" in rows[0][3]


def test_apply_failures_dont_stop_the_others(monkeypatch, tmp_path):
    f = FakeAppConfig(deployment_state="ROLLED_BACK")
    text = SHOP + "  - {name: other}\n"
    rows = apply_seed(monkeypatch, tmp_path, text, f)
    assert rows[0][:3] == ["appconfig profile", "shop/flags", "failed"] and "rolled back" in rows[0][3]
    assert rows[1] == ["appconfig application", "other", "updated", ""]

    def refuse(**kw):
        raise RuntimeError("boom")

    f = FakeAppConfig()
    f.create_application = refuse
    assert apply_seed(monkeypatch, tmp_path, "appconfig:\n  - {name: x}\n", f) == [
        ["appconfig application", "x", "failed", "boom"]
    ]


def test_a_deployment_that_never_ends_fails_the_profile(monkeypatch, tmp_path):
    monkeypatch.setattr(svc, "until", lambda *a, **k: False)
    f = FakeAppConfig(deployment_state="DEPLOYING")
    rows = apply_seed(monkeypatch, tmp_path, SHOP, f)
    assert rows[0][2] == "failed" and "still running" in rows[0][3]


def test_a_rolled_back_deployment_is_deployed_again(monkeypatch, tmp_path):
    f = FakeAppConfig()
    apply_seed(monkeypatch, tmp_path, SHOP, f)
    for d in f.deps:
        d["State"] = "ROLLED_BACK"
    rows = apply_seed(monkeypatch, tmp_path, SHOP, f)
    assert rows[0][2] == "updated" and len(made(f, "start_deployment")) == 4


# --------------------------------------------------------------------------- validation


def problems(text, tmp_path):
    with pytest.raises(seed.SeedError) as info:
        seed_of(text, tmp_path)
    return [p.format("seed.yaml") for p in info.value.problems]


def test_validation(tmp_path):
    text = (
        "appconfig:\n"
        "  - {description: x}\n"
        "  - {name: a, description: 1, environments: dev, profiles: x}\n"
        "  - name: b\n"
        "    environments: [dev, dev, '', 3]\n"
        "    profiles:\n"
        "      - nope\n"
        "      - {name: p, type: AWS.Other, content: [1], content_type: 5, size: 1}\n"
        "      - {name: p}\n"
        "      - {content: x}\n"
        "  - {name: a}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  appconfig[0]: a non-empty 'name' is required",
        "seed.yaml:3  appconfig[1].description: must be text",
        "seed.yaml:3  appconfig[1].environments: must be a list of environment names",
        "seed.yaml:3  appconfig[1].profiles: must be a list of profiles",
        "seed.yaml:5  appconfig[2].environments[1]: duplicate environment 'dev' (also at appconfig[2].environments[0])",
        "seed.yaml:5  appconfig[2].environments[2]: must be an environment name",
        "seed.yaml:5  appconfig[2].environments[3]: must be an environment name",
        "seed.yaml:7  appconfig[2].profiles[0]: each profile must be a mapping with a 'name'",
        "seed.yaml:8  appconfig[2].profiles[1].size: unknown field (allowed: content, content_type, name, type)",
        "seed.yaml:8  appconfig[2].profiles[1].type: must be one of AWS.Freeform, AWS.AppConfig.FeatureFlags",
        "seed.yaml:8  appconfig[2].profiles[1].content: must be a mapping (sent as JSON) or text",
        "seed.yaml:8  appconfig[2].profiles[1].content_type: must be a content type like application/json",
        "seed.yaml:9  appconfig[2].profiles[2].name: duplicate name 'p' (also at appconfig[2].profiles[1])",
        "seed.yaml:10  appconfig[2].profiles[3]: a non-empty 'name' is required",
        "seed.yaml:11  appconfig[3].name: duplicate name 'a' (also at appconfig[1])",
    ]


# --------------------------------------------------------------------------- export and import


def test_export_reads_hosted_profiles_back_and_round_trips(monkeypatch, tmp_path, populated):
    # a feature-flag profile with stamps, a JSON that isn't a mapping, a binary one and a profile in S3
    app_id = populated.apps[0]["Id"]
    for name, ptype, uri, body, ctype in [
        (
            "ff",
            "AWS.AppConfig.FeatureFlags",
            "hosted",
            b'{"flags": {"f": {"_createdAt": "x", "name": "f"}}}',
            "application/json",
        ),
        ("list", "AWS.Freeform", "hosted", b"[1, 2]", "application/json"),
        ("bin", "AWS.Freeform", "hosted", b"\xff\xfe", "application/octet-stream"),
        ("yml", "AWS.Freeform", "hosted", b"a: 1", "application/x-yaml"),
        ("remote", "AWS.Freeform", "s3://bucket/key", b"", ""),
    ]:
        prof = populated.create_configuration_profile(ApplicationId=app_id, Name=name, LocationUri=uri, Type=ptype)
        if body:
            populated.create_hosted_configuration_version(
                ApplicationId=app_id, ConfigurationProfileId=prof["Id"], Content=body, ContentType=ctype
            )
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: populated)
    opts = seed.ExportOptions(None, None, True)  # type: ignore[arg-type]
    out = svc.export(9297, opts)
    profiles = {p["name"]: p for p in out[0]["profiles"]}
    assert out[0]["name"] == "shop" and out[0]["environments"] == ["dev", "prod"]
    assert profiles["flags"] == {"name": "flags", "content": {"a": 1}}
    assert profiles["motd"] == {"name": "motd", "content": "hello"}
    assert profiles["ff"] == {
        "name": "ff",
        "type": "AWS.AppConfig.FeatureFlags",
        "content": {"flags": {"f": {"name": "f"}}},
    }
    assert profiles["list"] == {
        "name": "list",
        "content": "[1, 2]",
        "content_type": "application/json",
    }  # not a mapping: text
    assert profiles["yml"] == {"name": "yml", "content": "a: 1", "content_type": "application/x-yaml"}
    assert profiles["bin"] == {"name": "bin"} and "remote" not in profiles
    assert any("shop/remote" in n and "isn't hosted" in n for n in opts.notes)
    assert any("shop/bin" in n and "not text" in n for n in opts.notes)
    seed.load_text(json.dumps({"version": 1, "appconfig": out}), "seed.json", tmp_path)


def test_export_of_a_json_profile_applies_back_unchanged(monkeypatch, tmp_path, populated):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: populated)
    out = svc.export(9297, seed.ExportOptions(None, None, True))  # type: ignore[arg-type]
    text = json.dumps({"version": 1, "appconfig": out})
    rows = apply_seed(monkeypatch, tmp_path, text, populated)
    assert {r[2] for r in rows} == {"unchanged"}


def test_import_reads_a_real_account_and_warns_about_content(monkeypatch, populated):
    from awsemu import realaccount

    monkeypatch.setattr(realaccount, "client", lambda sess, service: populated)
    opts = seed.ImportOptions(region="eu-west-1", account="123456789012", data={})
    populated.calls.clear()
    out = svc.seed_import(object(), opts)
    assert out[0]["name"] == "shop"
    assert opts.notes[-1] == "2 AppConfig profile(s) copied with their content: check it holds no secrets"
    reads = {n for n, _ in populated.calls}
    assert not any(n.startswith(("start_", "update_")) for n in reads)


# --------------------------------------------------------------------------- cost


def test_only_the_data_plane_is_priced():
    from awsemu import cost

    assert svc.cost({"operation": "CreateApplication"}) == []
    calls = [{"service": "appconfigdata", "operation": "GetLatestConfiguration", "status": 200}] * 1000
    calls += [{"service": "appconfigdata", "operation": "StartConfigurationSession", "status": 201}]
    calls += [{"service": "appconfig", "operation": "ListApplications", "status": 200}]
    est = cost.estimate(calls)
    assert round(est.total, 6) == 0.0002 and est.unpriced == {}
