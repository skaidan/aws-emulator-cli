"""``awsemu cognito`` with a fake cognito-idp client."""

import json
import os
import types
from datetime import datetime

import pytest

from awsemu import envvars
from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.commands import cognito as cmd
from awsemu.errors import UsageError
from awsemu.services import cognito as svc
from tests.conftest import aws_error
from tests.test_services import FakeClient, patch_client

POOLS = {"UserPools": [{"Id": "us-east-1_a", "Name": "shop"}, {"Id": "us-east-1_b", "Name": "blog"}]}
APP = {"UserPoolClients": [{"ClientId": "c1", "ClientName": "app"}]}
AUTH = {
    "AuthenticationResult": {
        "IdToken": "id.tok",
        "AccessToken": "acc.tok",
        "RefreshToken": "ref.tok",
        "ExpiresIn": 3600,
        "TokenType": "Bearer",
    }
}


def fake(**more):
    base = {"list_user_pools": POOLS, "list_user_pool_clients": APP}
    return FakeClient(**{**base, **more})


@pytest.fixture
def cog(monkeypatch, running):
    f = fake(
        describe_user_pool={"UserPool": {"Id": "us-east-1_a", "Name": "shop", "EstimatedNumberOfUsers": 4}},
        admin_initiate_auth=AUTH,
    )
    patch_client(monkeypatch, cmd, f)
    return f


def call(f, op):
    return [kw for name, kw in f.calls if name == op]


def test_pool_create(runner, cog):
    cog.responses["create_user_pool"] = {"UserPool": {"Id": "us-east-1_new"}}
    cog.responses["create_user_pool_client"] = {"UserPoolClient": {"ClientId": "cid"}}
    out = runner.invoke(cli, ["cognito", "pool", "create", "shop"])
    assert out.exit_code == 0, out.output
    assert "us-east-1_new" in out.output and "cid" in out.output and "Passwords need" in out.output
    assert call(cog, "create_user_pool") == [{"PoolName": "shop"}]
    made = call(cog, "create_user_pool_client")[0]
    assert made["ClientName"] == "app" and made["UserPoolId"] == "us-east-1_new"
    assert made["ExplicitAuthFlows"] == svc.FLOWS and "GenerateSecret" not in made
    result = runner.invoke(cli, ["cognito", "pool", "create", "x", "--client", "web", "--json"])
    assert json.loads(result.output) == {"userPoolId": "us-east-1_new", "clientId": "cid", "name": "x"}
    assert call(cog, "create_user_pool_client")[1]["ClientName"] == "web"


def test_ls(runner, cog):
    out = runner.invoke(cli, ["cognito", "ls"]).output
    assert "shop" in out and "blog" in out and "app" in out and "4" in out
    data = json.loads(runner.invoke(cli, ["cognito", "ls", "--json"]).output)
    assert data[0] == {"userPoolId": "us-east-1_a", "name": "shop", "clients": ["app"], "users": 4}


def test_ls_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, fake(list_user_pools={"UserPools": []}))
    assert "No user pools" in runner.invoke(cli, ["cognito", "ls"]).output


def test_user_add_with_password(runner, cog):
    result = runner.invoke(
        cli, ["cognito", "user", "add", "shop", "a@b.co", "--password", "Pw123456!", "--attr", "name=Ann"]
    )
    assert result.exit_code == 0, result.output
    created = call(cog, "admin_create_user")[0]
    assert created["UserPoolId"] == "us-east-1_a" and created["Username"] == "a@b.co"
    assert created["MessageAction"] == "SUPPRESS"
    assert created["UserAttributes"] == [
        {"Name": "email", "Value": "a@b.co"},
        {"Name": "email_verified", "Value": "true"},
        {"Name": "name", "Value": "Ann"},
    ]
    assert call(cog, "admin_set_user_password") == [
        {"UserPoolId": "us-east-1_a", "Username": "a@b.co", "Password": "Pw123456!", "Permanent": True}
    ]


def test_user_add_prompts_with_confirmation(runner, cog):
    result = runner.invoke(cli, ["cognito", "user", "add", "shop", "a@b.co"], input="Pw123456!\nPw123456!\n")
    assert result.exit_code == 0, result.output
    assert call(cog, "admin_set_user_password")[0]["Password"] == "Pw123456!"
    assert "Pw123456!" not in result.output.replace("Pw123456!\nPw123456!\n", "")


def test_user_add_bad_password_leaves_no_user(runner, cog):
    def refuse(**kw):
        raise RuntimeError("policy")

    cog.responses["admin_set_user_password"] = refuse
    result = runner.invoke(cli, ["cognito", "user", "add", "shop", "a@b.co", "--password", "x"])
    assert result.exit_code != 0
    assert call(cog, "admin_delete_user") == [{"UserPoolId": "us-east-1_a", "Username": "a@b.co"}]


def test_users(runner, cog):
    cog.responses["list_users"] = {
        "Users": [
            {
                "Username": "a@b.co",
                "UserStatus": "CONFIRMED",
                "Enabled": True,
                "UserCreateDate": datetime(2026, 12, 1, 10, 30, 5),
                "Attributes": [{"Name": "email", "Value": "a@b.co"}],
            },
            {"Username": "x", "UserStatus": "FORCE_CHANGE_PASSWORD", "Enabled": False},
        ]
    }
    out = runner.invoke(cli, ["cognito", "users", "shop"]).output
    assert "a@b.co" in out and "CONFIRMED" in out and "2026-12-01 10:30:05" in out
    data = json.loads(runner.invoke(cli, ["cognito", "users", "shop", "--json"]).output)
    assert data == [
        {
            "username": "a@b.co",
            "status": "CONFIRMED",
            "enabled": True,
            "email": "a@b.co",
            "created": "2026-12-01T10:30:05",
        },
        {"username": "x", "status": "FORCE_CHANGE_PASSWORD", "enabled": False},
    ]


def test_token_output_and_call(runner, cog):
    out = runner.invoke(cli, ["cognito", "token", "shop", "a@b.co", "--password", "pw"])
    assert out.exit_code == 0, out.output
    assert "id_token      id.tok" in out.output and "access_token  acc.tok" in out.output and "3600s" in out.output
    assert call(cog, "admin_initiate_auth") == [
        {
            "UserPoolId": "us-east-1_a",
            "ClientId": "c1",
            "AuthFlow": "ADMIN_USER_PASSWORD_AUTH",
            "AuthParameters": {"USERNAME": "a@b.co", "PASSWORD": "pw"},
        }
    ]


def test_token_prompts_once(runner, cog):
    result = runner.invoke(cli, ["cognito", "token", "shop", "a@b.co"], input="secret\n")
    assert result.exit_code == 0, result.output
    assert call(cog, "admin_initiate_auth")[0]["AuthParameters"]["PASSWORD"] == "secret"


@pytest.mark.parametrize(
    "shell, line",
    [("/bin/bash", "export COGNITO_ID_TOKEN=id.tok"), ("/usr/bin/fish", "set -gx COGNITO_ID_TOKEN 'id.tok'")],
)
def test_token_export(runner, cog, monkeypatch, shell, line):
    monkeypatch.setenv("SHELL", shell)
    monkeypatch.setattr(envvars, "os", types.SimpleNamespace(**{**vars(os), "name": "posix"}))  # also on Windows
    out = runner.invoke(cli, ["cognito", "token", "shop", "a@b.co", "--password", "pw", "--export"]).output
    lines = out.splitlines()
    assert line in lines and len(lines) == 3
    assert "COGNITO_ACCESS_TOKEN" in out and "COGNITO_REFRESH_TOKEN" in out and "unset" not in out


def test_token_json(runner, cog):
    out = runner.invoke(cli, ["cognito", "token", "shop", "a@b.co", "--password", "pw", "--json"]).output
    assert json.loads(out) == {
        "idToken": "id.tok",
        "accessToken": "acc.tok",
        "expiresIn": 3600,
        "tokenType": "Bearer",
        "refreshToken": "ref.tok",
    }


def test_token_challenge(runner, cog):
    cog.responses["admin_initiate_auth"] = {"ChallengeName": "NEW_PASSWORD_REQUIRED"}
    result = runner.invoke(cli, ["cognito", "token", "shop", "a@b.co", "--password", "pw"])
    assert result.exit_code == 1
    assert "NEW_PASSWORD_REQUIRED" in result.output and "cognito user add" in result.output


def test_resolve_by_id_name_and_errors():
    f = fake(list_user_pools={"UserPools": [*POOLS["UserPools"], {"Id": "us-east-1_c", "Name": "shop"}]})
    assert svc.resolve(f, "us-east-1_b").name == "blog"
    assert svc.resolve(f, "blog").id == "us-east-1_b"
    with pytest.raises(UsageError, match="2 user pools"):
        svc.resolve(f, "shop")
    with pytest.raises(svc.CognitoError, match="no user pool"):
        svc.resolve(f, "nope")


def test_default_client():
    pool = svc.Pool("us-east-1_a", "shop")
    assert svc.default_client(fake(), pool) == "c1"
    two = fake(
        list_user_pool_clients={"UserPoolClients": [*APP["UserPoolClients"], {"ClientId": "c2", "ClientName": "web"}]}
    )
    with pytest.raises(UsageError, match="2 clients") as err:
        svc.default_client(two, pool)
    assert "--client" in err.value.hint and "web (c2)" in err.value.hint
    assert svc.default_client(two, pool, "web") == "c2" and svc.default_client(two, pool, "c1") == "c1"
    with pytest.raises(svc.CognitoError, match="no client 'zzz'"):
        svc.default_client(two, pool, "zzz")
    with pytest.raises(svc.CognitoError, match="no clients"):
        svc.default_client(fake(list_user_pool_clients={"UserPoolClients": []}), pool)


def test_registry_hooks(monkeypatch):
    f = fake()
    assert svc.names(f) == ["shop", "blog"]
    assert list(svc.SERVICE.completions["userpool"](f, "")) == ["us-east-1_a", "shop", "us-east-1_b", "blog"]
    with pytest.raises(svc.CognitoError):
        svc.describe(parse_arn("arn:aws:cognito-idp:us-east-1:0:userpool"), 9297, "x")
    f = fake(describe_user_pool={"UserPool": {"Id": "us-east-1_a", "Name": "shop", "EstimatedNumberOfUsers": 2}})
    monkeypatch.setattr("awsemu.clients.client", lambda service, port, **kw: f)
    got = svc.describe(parse_arn("arn:aws:cognito-idp:us-east-1:0:userpool/us-east-1_a"), 9297, "x")
    assert got["UserPool"]["EstimatedNumberOfUsers"] == 2 and got["Clients"] == [
        {"ClientId": "c1", "ClientName": "app"}
    ]


# --------------------------------------------------------------------------- credentials


IDENTITY_POOL = "us-east-1:pool-1"
PROVIDER = "cognito-idp.us-east-1.amazonaws.com/us-east-1_a"


def identity_fake(**more):
    base = {
        "list_identity_pools": {"IdentityPools": [{"IdentityPoolId": IDENTITY_POOL, "IdentityPoolName": "shop-ids"}]},
        "describe_identity_pool": {"CognitoIdentityProviders": [{"ProviderName": PROVIDER, "ClientId": "c1"}]},
        "get_id": {"IdentityId": "us-east-1:id-1"},
        "get_credentials_for_identity": {
            "Credentials": {
                "AccessKeyId": "AKIAX",
                "SecretKey": "sek",
                "SessionToken": "tok",
                "Expiration": datetime(2026, 12, 2, 1, 0, 0),
            }
        },
    }
    return FakeClient(**{**base, **more})


@pytest.fixture
def creds(monkeypatch, running, cog):
    ident = identity_fake()
    monkeypatch.setattr(cmd, "client", lambda service, port: ident if service == "cognito-identity" else cog)
    return ident


def test_credentials_exchange_the_id_token(runner, cog, creds):
    out = runner.invoke(cli, ["cognito", "credentials", "shop", "a@b.co", "--password", "pw"])
    assert out.exit_code == 0, out.output
    assert "AccessKeyId    AKIAX" in out.output and "SessionToken   tok" in out.output
    logins = {PROVIDER: "id.tok"}
    assert call(creds, "get_id") == [{"IdentityPoolId": IDENTITY_POOL, "Logins": logins}]
    assert call(creds, "get_credentials_for_identity") == [{"IdentityId": "us-east-1:id-1", "Logins": logins}]


def test_credentials_json_and_export(runner, cog, creds, monkeypatch):
    data = json.loads(
        runner.invoke(cli, ["cognito", "credentials", "shop", "a@b.co", "--password", "pw", "--json"]).output
    )
    assert data == {
        "accessKeyId": "AKIAX",
        "secretKey": "sek",
        "sessionToken": "tok",
        "identityId": "us-east-1:id-1",
        "expiration": "2026-12-02T01:00:00",
    }
    monkeypatch.setenv("SHELL", "/bin/bash")
    monkeypatch.setattr(envvars, "os", types.SimpleNamespace(**{**vars(os), "name": "posix"}))  # also on Windows
    out = runner.invoke(cli, ["cognito", "credentials", "shop", "a@b.co", "--password", "pw", "--export"]).output
    assert out.splitlines() == [
        "export AWS_ACCESS_KEY_ID=AKIAX",
        "export AWS_SECRET_ACCESS_KEY=sek",
        "export AWS_SESSION_TOKEN=tok",
    ]


def test_credentials_without_an_identity_pool(runner, cog, creds):
    creds.responses["list_identity_pools"] = {"IdentityPools": []}
    result = runner.invoke(cli, ["cognito", "credentials", "shop", "a@b.co", "--password", "pw"])
    assert result.exit_code == 1
    assert "no identity pool trusts shop" in result.output and "identity_pool: true" in result.output


# --------------------------------------------------------------------------- seeds


def seed_of(text, tmp_path):
    from awsemu import seed

    return seed.load_text(text, "seed.yaml", tmp_path)


def apply_seed(monkeypatch, seed, **fakes):
    from awsemu.seeding import Report

    every = {"cognito-idp": FakeClient(), "cognito-identity": FakeClient(), "iam": FakeClient(), **fakes}
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: every[service])
    report = Report()
    svc.apply(seed, 9297, report)
    return report.rows, every


def test_apply_creates_pool_clients_and_users(monkeypatch, tmp_path):
    monkeypatch.setenv("SHOP_ANA", "Passw0rd!ana")
    seed = seed_of(
        "user_pools:\n  - name: shop\n    clients: [web, mobile]\n    users:\n"
        "      - {email: ana@b.co, password_env: SHOP_ANA, attributes: {name: Ana, age: 3}}\n"
        "      - {email: bob@b.co, password: Passw0rd!bob}\n",
        tmp_path,
    )
    idp = FakeClient(
        list_user_pools=[{"UserPools": []}],
        list_user_pool_clients=[{"UserPoolClients": []}],
        create_user_pool={"UserPool": {"Id": "us-east-1_a"}},
        create_user_pool_client={"UserPoolClient": {"ClientId": "c1"}},
        admin_get_user=lambda **kw: (_ for _ in ()).throw(aws_error("UserNotFoundException")),
    )
    rows, _ = apply_seed(monkeypatch, seed, **{"cognito-idp": idp})
    assert rows == [
        ["user pool", "shop", "created", ""],
        ["user pool client", "shop/web", "created", ""],
        ["user pool client", "shop/mobile", "created", ""],
        ["user", "shop/ana@b.co", "created", ""],
        ["user", "shop/bob@b.co", "created", ""],
    ]
    assert call(idp, "create_user_pool") == [{"PoolName": "shop"}]
    assert [c["ClientName"] for c in call(idp, "create_user_pool_client")] == ["web", "mobile"]
    ana = call(idp, "admin_create_user")[0]
    assert ana["MessageAction"] == "SUPPRESS" and {"Name": "age", "Value": "3"} in ana["UserAttributes"]
    assert [c["Password"] for c in call(idp, "admin_set_user_password")] == ["Passw0rd!ana", "Passw0rd!bob"]


def test_apply_again_updates_users_and_leaves_the_rest(monkeypatch, tmp_path):
    seed = seed_of(
        "user_pools:\n  - name: shop\n    users: [{email: a@b.co, password: pw, attributes: {name: Ana}}]\n", tmp_path
    )
    idp = fake()  # the pool and its client "app" are there, and so is the user
    rows, _ = apply_seed(monkeypatch, seed, **{"cognito-idp": idp})
    assert rows == [
        ["user pool", "shop", "unchanged", ""],
        ["user pool client", "shop/app", "unchanged", ""],
        ["user", "shop/a@b.co", "updated", ""],
    ]
    assert [c for c in idp.calls if c[0].startswith("create_") or c[0] == "admin_create_user"] == []
    assert call(idp, "admin_set_user_password")[0]["Permanent"] is True
    assert call(idp, "admin_update_user_attributes")[0]["UserAttributes"] == [{"Name": "name", "Value": "Ana"}]


def test_apply_reports_a_missing_password_variable_and_goes_on(monkeypatch, tmp_path):
    monkeypatch.delenv("NOPE_PASSWORD", raising=False)
    seed = seed_of(
        "user_pools:\n  - name: shop\n    users:\n      - {email: a@b.co, password_env: NOPE_PASSWORD}\n"
        "      - {email: b@b.co, password: pw}\n",
        tmp_path,
    )
    rows, _ = apply_seed(monkeypatch, seed, **{"cognito-idp": fake()})
    assert rows[2][:3] == ["user", "shop/a@b.co", "failed"] and "NOPE_PASSWORD isn't set" in rows[2][3]
    assert rows[3][:3] == ["user", "shop/b@b.co", "updated"]


def test_apply_failing_pool_skips_its_users(monkeypatch, tmp_path):
    seed = seed_of("user_pools:\n  - {name: shop, users: [{email: a@b.co, password: pw}]}\n", tmp_path)
    idp = fake(list_user_pools={"UserPools": [*POOLS["UserPools"], {"Id": "us-east-1_c", "Name": "shop"}]})
    rows, _ = apply_seed(monkeypatch, seed, **{"cognito-idp": idp})
    assert len(rows) == 1 and rows[0][:3] == ["user pool", "shop", "failed"]


def test_apply_identity_pool_creates_it_with_a_role(monkeypatch, tmp_path):
    seed = seed_of("user_pools:\n  - {name: shop, identity_pool: true}\n", tmp_path)
    ident = FakeClient(
        list_identity_pools=[{"IdentityPools": []}],
        create_identity_pool={"IdentityPoolId": IDENTITY_POOL},
        get_identity_pool_roles={"Roles": {}},
    )
    iam = FakeClient(
        get_role=lambda **kw: (_ for _ in ()).throw(aws_error("NoSuchEntity")),
        create_role={"Role": {"Arn": "arn:aws:iam::0:role/shop-authenticated"}},
    )
    rows, _ = apply_seed(monkeypatch, seed, **{"cognito-idp": fake(), "cognito-identity": ident, "iam": iam})
    assert rows[-1] == ["identity pool", "shop-ids", "created", "role shop-authenticated"]
    made = call(ident, "create_identity_pool")[0]
    assert made["IdentityPoolName"] == "shop-ids" and made["AllowUnauthenticatedIdentities"] is False
    assert made["CognitoIdentityProviders"] == [
        {"ProviderName": PROVIDER, "ClientId": "c1", "ServerSideTokenCheck": False}
    ]
    assert call(ident, "set_identity_pool_roles") == [
        {"IdentityPoolId": IDENTITY_POOL, "Roles": {"authenticated": "arn:aws:iam::0:role/shop-authenticated"}}
    ]
    role = call(iam, "create_role")[0]
    trust = json.loads(role["AssumeRolePolicyDocument"])["Statement"][0]
    assert role["RoleName"] == "shop-authenticated"
    assert trust["Principal"] == {"Federated": "cognito-identity.amazonaws.com"}
    assert trust["Action"] == "sts:AssumeRoleWithWebIdentity"
    assert trust["Condition"]["StringEquals"] == {"cognito-identity.amazonaws.com:aud": IDENTITY_POOL}


def test_apply_identity_pool_unchanged_and_updated(monkeypatch, tmp_path):
    seed = seed_of("user_pools:\n  - {name: shop, identity_pool: true}\n", tmp_path)
    role = "arn:aws:iam::0:role/shop-authenticated"
    ident = identity_fake(get_identity_pool_roles={"Roles": {"authenticated": role}})
    iam = FakeClient(get_role={"Role": {"Arn": role}})
    rows, _ = apply_seed(monkeypatch, seed, **{"cognito-idp": fake(), "cognito-identity": ident, "iam": iam})
    assert rows[-1][:3] == ["identity pool", "shop-ids", "unchanged"]
    assert not [c for c in ident.calls if c[0].startswith(("create_", "update_", "set_"))]
    # a second client appears: the identity pool must trust it too
    idp = fake(
        list_user_pool_clients={"UserPoolClients": [*APP["UserPoolClients"], {"ClientId": "c2", "ClientName": "web"}]}
    )
    rows, _ = apply_seed(monkeypatch, seed, **{"cognito-idp": idp, "cognito-identity": ident, "iam": iam})
    assert rows[-1][:3] == ["identity pool", "shop-ids", "updated"]
    assert [p["ClientId"] for p in call(ident, "update_identity_pool")[0]["CognitoIdentityProviders"]] == ["c1", "c2"]


def test_export_has_pools_and_clients_but_not_users(monkeypatch, tmp_path):
    from awsemu import seed

    idp = fake(
        list_user_pools={"UserPools": [{"Id": "us-east-1_a", "Name": "shop"}, {"Id": "us-east-1_b", "Name": "blog"}]},
        list_user_pool_clients=lambda **kw: {
            "UserPoolClients": [{"ClientId": "c", "ClientName": "app" if kw["UserPoolId"] == "us-east-1_b" else "web"}]
        },
        list_users=lambda **kw: {
            "Users": (
                [
                    {
                        "Username": "u1",
                        "Attributes": [
                            {"Name": "sub", "Value": "x"},
                            {"Name": "email", "Value": "ana@example.com"},
                            {"Name": "email_verified", "Value": "true"},
                            {"Name": "name", "Value": "Ana"},
                        ],
                    },
                    {"Username": "u2", "Attributes": []},
                ]
                if kw["UserPoolId"] == "us-east-1_a"
                else []
            )
        },
    )
    ident = identity_fake()
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: ident if service == "cognito-identity" else idp)
    opts = seed.ExportOptions(None, tmp_path, False)
    assert svc.export(9297, opts) == [{"name": "shop", "clients": ["web"], "identity_pool": True}, {"name": "blog"}]
    assert opts.notes == [
        "skipped 2 user(s) of shop (passwords can't be read; list them under 'users:' with "
        + "'password' or 'password_env')"
    ]


def test_exported_users_apply_again_once_the_variable_is_set(monkeypatch, tmp_path):
    seed = seed_of(
        "user_pools:\n  - name: shop\n    users:\n"
        "      - {email: ana@example.com, password_env: SHOP_ANA_EXAMPLE_COM_PASSWORD}\n",
        tmp_path,
    )
    monkeypatch.setenv("SHOP_ANA_EXAMPLE_COM_PASSWORD", "pw")
    rows, _ = apply_seed(monkeypatch, seed, **{"cognito-idp": fake()})
    assert rows[-1][:3] == ["user", "shop/ana@example.com", "updated"]


# --------------------------------------------------------------------------- the pytest fixture


def test_fixture_factory_makes_a_signed_in_user():
    from awsemu import pytest_plugin as plugin

    idp = fake(
        list_user_pools=[{"UserPools": []}],
        create_user_pool={"UserPool": {"Id": "us-east-1_a"}},
        create_user_pool_client={"UserPoolClient": {"ClientId": "c1"}},
        list_user_pool_clients=[{"UserPoolClients": []}],
        admin_get_user=lambda **kw: (_ for _ in ()).throw(aws_error("UserNotFoundException")),
        admin_initiate_auth=AUTH,
    )

    class Emu:
        def client(self, service):
            assert service == "cognito-idp"
            return idp

    user = plugin._cognito_user(Emu(), "test", None, None)
    assert user.pool_id == "us-east-1_a" and user.client_id == "c1"
    assert user.id_token == "id.tok" and user.access_token == "acc.tok"
    assert user.email.endswith("@example.com") and len(user.password) >= 8
    assert call(idp, "admin_set_user_password")[0]["Password"] == user.password
    again = plugin._cognito_user(Emu(), "test", "me@x.io", "Passw0rd!x")
    assert (again.email, again.password) == ("me@x.io", "Passw0rd!x")
