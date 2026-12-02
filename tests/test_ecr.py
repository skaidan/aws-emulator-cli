"""``awsemu ecr`` and the ``repositories`` seed section, with a fake ECR shaped like botocore's model."""

import base64
import json
import subprocess

import pytest
from botocore.exceptions import ClientError

from awsemu import seed
from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.commands import ecr as cmd
from awsemu.errors import RuntimeErrorWithHint, UsageError
from awsemu.seeding import Report
from awsemu.services import ecr as svc
from tests.test_services import FakeClient, patch_client

URI = "000000000000.dkr.ecr.us-east-1.localhost"
BAD_NAME = "must be 2-256 characters: lowercase letters, digits and . _ - (and / between parts)"
FULL = "name: app/web, scan_on_push: true, tag_mutability: IMMUTABLE"
POLICY = {"rules": [{"rulePriority": 1, "selection": {"tagStatus": "any"}, "action": {"type": "expire"}}]}


def conforms(service, op, response):
    """Raise unless ``response`` only has fields the botocore model of ``op`` returns (nested too)."""
    import botocore.session
    from botocore import xform_name

    model = botocore.session.get_session().get_service_model(service)
    ops = {xform_name(n): n for n in model.operation_names}
    assert op in ops, f"{service} has no operation {op}"

    def walk(shape, value, where):
        if shape.type_name == "structure" and isinstance(value, dict):
            for key, item in value.items():
                assert key in shape.members, f"{where}.{key} isn't in the {shape.name} the model returns"
                walk(shape.members[key], item, f"{where}.{key}")
        elif shape.type_name == "list" and isinstance(value, list):
            for item in value:
                walk(shape.member, item, where + "[]")

    output = model.operation_model(ops[op]).output_shape
    if output is not None:
        walk(output, response, op)
    return response


def not_found(op, code="RepositoryNotFoundException"):
    return ClientError({"Error": {"Code": code, "Message": "The repository does not exist"}}, op)


def repo(name, scan=False, mutability="MUTABLE"):
    return {
        "repositoryArn": f"arn:aws:ecr:us-east-1:000000000000:repository/{name}",
        "registryId": "000000000000",
        "repositoryName": name,
        "repositoryUri": f"{URI}/{name}",
        "createdAt": "2026-12-02T09:00:00+00:00",
        "imageTagMutability": mutability,
        "imageScanningConfiguration": {"scanOnPush": scan},
        "encryptionConfiguration": {"encryptionType": "AES256"},
    }


def image(name, digest, *tags):
    out = {"registryId": "000000000000", "repositoryName": name, "imageDigest": digest, "imageSizeInBytes": 90}
    if tags:
        out["imageTags"] = list(tags)
    return out


class Ecr(FakeClient):
    """Repositories by name, with their images and lifecycle policies; every answer is checked against botocore."""

    def __init__(self, repos=(), images=None, policies=None, **more):
        self.repos = {r["repositoryName"]: dict(r) for r in repos}
        self.images = images or {}
        self.policies = dict(policies or {})
        self.token = base64.b64encode(b"AWS:s3cr3t-password").decode()

        def need(name, op):
            if name not in self.repos:
                raise not_found(op)

        def describe_repositories(repositoryNames=None, **kw):
            for n in repositoryNames or []:
                need(n, "DescribeRepositories")
            found = [self.repos[n] for n in (repositoryNames or sorted(self.repos))]
            return {"repositories": found}

        def describe_images(repositoryName, **kw):
            need(repositoryName, "DescribeImages")
            return {"imageDetails": self.images.get(repositoryName, [])}

        def create_repository(repositoryName, imageTagMutability="MUTABLE", imageScanningConfiguration=None):
            self.repos[repositoryName] = repo(
                repositoryName, (imageScanningConfiguration or {}).get("scanOnPush", False), imageTagMutability
            )
            return {"repository": self.repos[repositoryName]}

        def get_policy(repositoryName):
            need(repositoryName, "GetLifecyclePolicy")
            if repositoryName not in self.policies:
                raise not_found("GetLifecyclePolicy", "LifecyclePolicyNotFoundException")
            return {
                "registryId": "0",
                "repositoryName": repositoryName,
                "lifecyclePolicyText": self.policies[repositoryName],
            }

        def put_policy(repositoryName, lifecyclePolicyText):
            need(repositoryName, "PutLifecyclePolicy")
            self.policies[repositoryName] = lifecyclePolicyText
            return {"repositoryName": repositoryName, "lifecyclePolicyText": lifecyclePolicyText}

        def put_scan(repositoryName, imageScanningConfiguration):
            self.repos[repositoryName]["imageScanningConfiguration"] = imageScanningConfiguration
            return {"repositoryName": repositoryName, "imageScanningConfiguration": imageScanningConfiguration}

        def put_mutability(repositoryName, imageTagMutability):
            self.repos[repositoryName]["imageTagMutability"] = imageTagMutability
            return {"repositoryName": repositoryName, "imageTagMutability": imageTagMutability}

        responses = {
            "describe_repositories": describe_repositories,
            "describe_images": describe_images,
            "create_repository": create_repository,
            "get_lifecycle_policy": get_policy,
            "put_lifecycle_policy": put_policy,
            "put_image_scanning_configuration": put_scan,
            "put_image_tag_mutability": put_mutability,
            "get_authorization_token": lambda: {
                "authorizationData": [
                    {
                        "authorizationToken": self.token,
                        "expiresAt": "2026-12-03T05:00:00+00:00",
                        "proxyEndpoint": "https://127.0.0.1:4599",
                    }
                ]
            },
        }
        super().__init__(**{**responses, **more})
        self.paged = []

    def get_paginator(self, op):
        self.paged.append(op)
        paginator = super().get_paginator(op)
        pages = paginator.paginate
        paginator.paginate = lambda **kw: (conforms("ecr", op, page) for page in pages(**kw))
        return paginator

    def __getattr__(self, op):
        call = super().__getattr__(op)

        def checked(**kwargs):
            return conforms("ecr", op, call(**kwargs))

        return checked


def call(f, op):
    return [kw for name, kw in f.calls if name == op]


@pytest.fixture
def ecr(monkeypatch, running):
    f = Ecr(
        [repo("app/web", scan=True), repo("app/api", mutability="IMMUTABLE")],
        images={
            "app/web": [
                image("app/web", "sha256:a", "v1", "latest"),
                image("app/web", "sha256:b", "v2", "latest"),
                image("app/web", "sha256:c"),
            ]
        },
    )
    patch_client(monkeypatch, cmd, f)
    return f


# --------------------------------------------------------------------------- ls, describe


def test_ls_table_and_json(runner, ecr):
    out = runner.invoke(cli, ["ecr", "ls"]).output
    assert "app/web" in out and "app/api" in out and f"{URI}/app/web" in out and "latest, v1, v2" in out
    data = json.loads(runner.invoke(cli, ["ecr", "ls", "--json"]).output)
    assert data == [
        {"repository": "app/api", "uri": f"{URI}/app/api", "images": 0, "tags": []},
        {"repository": "app/web", "uri": f"{URI}/app/web", "images": 3, "tags": ["latest", "v1", "v2"]},
    ]


def test_ls_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, Ecr())
    assert "No repositories" in runner.invoke(cli, ["ecr", "ls"]).output


def test_ls_shortens_a_long_tag_list(runner, monkeypatch, running):
    tags = [f"t{i}" for i in range(9)]
    patch_client(monkeypatch, cmd, Ecr([repo("big")], images={"big": [image("big", "sha256:a", *tags)]}))
    out = runner.invoke(cli, ["ecr", "ls"]).output
    assert "t4 ..." in out and "t5" not in out


def test_names_and_details_and_describe(monkeypatch):
    f = Ecr([repo("app/web")], images={"app/web": [image("app/web", "sha256:a", "v1")]})
    assert svc.names(f) == ["app/web"]
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    arn = "arn:aws:ecr:us-east-1:000000000000:repository/app/web"
    got = svc.describe(parse_arn(arn), 9297, arn)
    assert got["Repository"]["repositoryName"] == "app/web" and got["Images"][0]["imageTags"] == ["v1"]
    with pytest.raises(UsageError):
        svc.describe(parse_arn("arn:aws:ecr:us-east-1:000000000000:other/x"), 9297, "x")


# --------------------------------------------------------------------------- login


def test_login_gives_the_password_through_stdin_never_the_command_line(runner, ecr, monkeypatch):
    ran = []

    def fake_run(cmd, **kw):
        ran.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, "Login Succeeded", "")

    monkeypatch.setattr(svc.subprocess, "run", fake_run)
    result = runner.invoke(cli, ["ecr", "login"])
    assert result.exit_code == 0, result.output
    ((argv, kw),) = ran
    assert argv == ["docker", "login", "--username", "AWS", "--password-stdin", "127.0.0.1:4599"]
    assert kw["input"] == "s3cr3t-password" and "s3cr3t-password" not in " ".join(argv)
    assert (
        "logged in to 127.0.0.1:4599" in result.output and "docker pull 127.0.0.1:4599/REPOSITORY:TAG" in result.output
    )
    assert "s3cr3t-password" not in result.output


def test_login_print_shows_the_password_and_runs_nothing(runner, ecr, monkeypatch):
    def refuse(*a, **kw):
        raise AssertionError("docker must not run")

    monkeypatch.setattr(svc.subprocess, "run", refuse)
    result = runner.invoke(cli, ["ecr", "login", "--print"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "s3cr3t-password\n"
    assert "docker login -u AWS --password-stdin 127.0.0.1:4599" in result.stderr


def test_login_explains_how_to_trust_the_certificate(runner, ecr, monkeypatch, running):
    stderr = "Get https://10.0.0.5:4599/v2/: tls: failed to verify certificate: x509: unknown authority"
    monkeypatch.setattr(svc.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", stderr))
    result = runner.invoke(cli, ["ecr", "login"])
    assert result.exit_code == 1
    assert "x509" in result.output and "/etc/docker/certs.d/127.0.0.1:4599/ca.crt" in result.output
    assert str(running.ca) in result.output and "insecure-registries" in result.output


def test_login_other_docker_failures_have_no_trust_hint(monkeypatch):
    monkeypatch.setattr(
        svc.subprocess,
        "run",
        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "Cannot connect to the Docker daemon"),
    )
    with pytest.raises(RuntimeErrorWithHint) as info:
        svc.login(9297, svc.Registry("127.0.0.1:4599", "AWS", "pw"))
    assert "Cannot connect" in str(info.value) and info.value.hint is None


def test_login_without_docker(monkeypatch):
    def missing(*a, **kw):
        raise FileNotFoundError("docker")

    monkeypatch.setattr(svc.subprocess, "run", missing)
    with pytest.raises(RuntimeErrorWithHint, match="docker isn't installed"):
        svc.login(9297, svc.Registry("127.0.0.1:4599", "AWS", "pw"))


def test_registry_reads_the_token_and_the_endpoint():
    reg = svc.registry(Ecr())
    assert (reg.host, reg.username, reg.password) == ("127.0.0.1:4599", "AWS", "s3cr3t-password")


# --------------------------------------------------------------------------- seeds


def seed_of(text, tmp_path):
    return seed.load_text(text, "seed.yaml", tmp_path)


def apply_seed(monkeypatch, tmp_path, text, f):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    report = Report()
    svc.apply(seed_of(text, tmp_path), 9297, report)
    return report.rows


def test_apply_creates_repositories_with_their_settings_and_policy(monkeypatch, tmp_path):
    f = Ecr()
    text = (
        "repositories:\n  - {name: app/web, scan_on_push: true, tag_mutability: IMMUTABLE,"
        f" lifecycle_policy: {json.dumps(POLICY)}}}\n  - {{name: app/api}}\n"
    )
    assert apply_seed(monkeypatch, tmp_path, text, f) == [
        ["repository", "app/web", "created", ""],
        ["repository", "app/api", "created", ""],
    ]
    assert call(f, "create_repository")[0] == {
        "repositoryName": "app/web",
        "imageTagMutability": "IMMUTABLE",
        "imageScanningConfiguration": {"scanOnPush": True},
    }
    assert call(f, "create_repository")[1]["imageTagMutability"] == "MUTABLE"
    assert json.loads(f.policies["app/web"]) == POLICY and "app/api" not in f.policies


def test_apply_unchanged_and_only_what_the_seed_says(monkeypatch, tmp_path):
    f = Ecr([repo("app/web", scan=True, mutability="IMMUTABLE")], policies={"app/web": json.dumps(POLICY)})
    text = f"repositories:\n  - {{{FULL}, lifecycle_policy: {json.dumps(POLICY)}}}\n"
    assert apply_seed(monkeypatch, tmp_path, text, f)[0][2] == "unchanged"
    assert apply_seed(monkeypatch, tmp_path, "repositories:\n  - {name: app/web}\n", f)[0][2] == "unchanged"
    assert not call(f, "put_image_scanning_configuration") and not call(f, "put_lifecycle_policy")


def test_apply_updates_what_differs(monkeypatch, tmp_path):
    f = Ecr([repo("app/web")], policies={"app/web": '{"rules": []}'})
    text = f"repositories:\n  - {{{FULL}, lifecycle_policy: {json.dumps(POLICY)}}}\n"
    assert apply_seed(monkeypatch, tmp_path, text, f)[0][2] == "updated"
    assert f.repos["app/web"]["imageScanningConfiguration"] == {"scanOnPush": True}
    assert f.repos["app/web"]["imageTagMutability"] == "IMMUTABLE"
    assert json.loads(f.policies["app/web"]) == POLICY
    assert apply_seed(monkeypatch, tmp_path, text, f)[0][2] == "unchanged"


def test_apply_adds_a_policy_to_a_repository_without_one(monkeypatch, tmp_path):
    f = Ecr([repo("app/web")])
    text = f"repositories:\n  - {{name: app/web, lifecycle_policy: {json.dumps(POLICY)}}}\n"
    assert apply_seed(monkeypatch, tmp_path, text, f)[0][2] == "updated"
    assert json.loads(f.policies["app/web"]) == POLICY


def test_apply_reports_errors_and_goes_on(monkeypatch, tmp_path):
    def refuse(repositoryName, **kw):
        if repositoryName == "bad/one":
            raise RuntimeError("boom")
        return {"repository": repo(repositoryName)}

    f = Ecr(create_repository=refuse)
    rows = apply_seed(monkeypatch, tmp_path, "repositories:\n  - {name: bad/one}\n  - {name: good/one}\n", f)
    assert rows == [["repository", "bad/one", "failed", "boom"], ["repository", "good/one", "created", ""]]


def test_a_missing_repository_is_the_only_error_that_means_create(monkeypatch, tmp_path):
    def broken(**kw):
        raise ClientError({"Error": {"Code": "ServerException", "Message": "down"}}, "DescribeRepositories")

    f = Ecr(describe_repositories=broken)
    rows = apply_seed(monkeypatch, tmp_path, "repositories:\n  - {name: app/web}\n", f)
    assert rows[0][2] == "failed" and not call(f, "create_repository")


def problems(text, tmp_path):
    with pytest.raises(seed.SeedError) as info:
        seed_of(text, tmp_path)
    return [p.format("seed.yaml") for p in info.value.problems]


def test_validation(tmp_path):
    text = (
        "repositories:\n"
        "  - {scan_on_push: true}\n"
        "  - {name: Upper/Case}\n"
        "  - {name: a}\n"
        "  - {name: ok/name, scan_on_push: yes please, tag_mutability: sometimes, lifecycle_policy: nope}\n"
        "  - {name: ok/name, size: 2}\n"
        "  - {name: bad//slash}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  repositories[0]: a non-empty 'name' is required",
        "seed.yaml:3  repositories[1].name: " + BAD_NAME,
        "seed.yaml:4  repositories[2].name: " + BAD_NAME,
        "seed.yaml:5  repositories[3].scan_on_push: must be true or false",
        "seed.yaml:5  repositories[3].tag_mutability: must be one of MUTABLE, IMMUTABLE",
        "seed.yaml:5  repositories[3].lifecycle_policy: must be a mapping (the lifecycle policy)",
        "seed.yaml:6  repositories[4].size: unknown field "
        "(allowed: lifecycle_policy, name, scan_on_push, tag_mutability)",
        "seed.yaml:6  repositories[4].name: duplicate name 'ok/name' (also at repositories[3])",
        "seed.yaml:7  repositories[5].name: " + BAD_NAME,
    ]


def test_export_keeps_what_isnt_the_default_and_round_trips(monkeypatch, tmp_path):
    f = Ecr(
        [repo("app/web", scan=True), repo("app/api", mutability="IMMUTABLE"), repo("plain")],
        policies={"app/web": json.dumps(POLICY)},
    )
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    out = svc.export(9297, seed.ExportOptions(None, None, True))  # type: ignore[arg-type]
    assert out == [
        {"name": "app/api", "tag_mutability": "IMMUTABLE"},
        {"name": "app/web", "scan_on_push": True, "lifecycle_policy": POLICY},
        {"name": "plain"},
    ]
    seed.load_text(json.dumps({"version": 1, "repositories": out}), "seed.json", tmp_path)
    assert not call(f, "describe_images")  # never the images


def test_import_reads_a_real_account_without_images(monkeypatch):
    from awsemu import realaccount

    f = Ecr([repo("app/web", scan=True)])
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f)
    opts = seed.ImportOptions(region="eu-west-1", account="123456789012", data={})
    assert svc.seed_import(object(), opts) == [{"name": "app/web", "scan_on_push": True}]
    assert opts.notes == ["1 ECR repositories: images aren't copied"]
    assert not call(f, "get_authorization_token") and not call(f, "describe_images")


# --------------------------------------------------------------------------- botocore


def test_every_operation_awsemu_calls_exists_in_botocore_with_those_arguments(
    monkeypatch, tmp_path, runner, ecr, running
):
    """Run each path against a fake that records, then check names and arguments against botocore's model."""
    import botocore.session
    from botocore import xform_name

    f = Ecr([repo("old")], policies={"old": '{"rules": []}'})
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    text = (
        f"repositories:\n  - {{name: new/one, scan_on_push: true, lifecycle_policy: {json.dumps(POLICY)}}}\n"
        f"  - {{{FULL.replace('app/web', 'old')}, lifecycle_policy: {json.dumps(POLICY)}}}\n"
    )
    svc.apply(seed_of(text, tmp_path), 9297, Report())
    svc.repositories(f)
    svc.details(9297, "old")
    svc.export(9297, seed.ExportOptions(None, None, True))  # type: ignore[arg-type]
    svc.registry(f)
    model = botocore.session.get_session().get_service_model("ecr")
    ops = {xform_name(n): n for n in model.operation_names}
    asked = {name for name, _ in f.calls} | set(f.paged)
    assert {
        "create_repository",
        "put_lifecycle_policy",
        "put_image_scanning_configuration",
        "put_image_tag_mutability",
    } <= asked
    for name, kwargs in f.calls:
        assert name in ops, f"ecr has no operation {name}"
        assert set(kwargs) <= set(model.operation_model(ops[name]).input_shape.members)
    assert set(f.paged) <= set(ops) and all(
        botocore.session.get_session()
        .create_client("ecr", region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b")
        .can_paginate(op)
        for op in f.paged
    )
