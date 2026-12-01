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
