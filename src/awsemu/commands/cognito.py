"""``awsemu cognito``: Cognito user pools, their users and tokens."""

from __future__ import annotations

import click

from .. import envvars, ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import cognito as svc
from ..services import pages
from ..services.cognito import CreatedOut, PoolOut, TokenOut, UserOut
from ._common import parse_kv

PASSWORD_HELP = "The password (it ends up in your shell history; leave it out to be asked)."


def _idp(c: Ctx):
    return client("cognito-idp", c.port)


def _password(value: str | None, confirm: bool) -> str:
    if value is not None:
        return value
    return click.prompt("Password", hide_input=True, confirmation_prompt=confirm)


@click.group()
def cognito():
    """Cognito user pools: pools, users and tokens."""


@cognito.group(name="pool")
def pool_group():
    """Create user pools."""


@pool_group.command(name="create")
@click.argument("name")
@click.option("--client", "client_name", default="app", show_default=True, help="Name of the app client to create.")
@json_option
@pass_ctx
@handle_errors
def pool_create(c: Ctx, name: str, client_name: str, as_json: bool):
    """Create a user pool and one app client (no secret).

    The client allows USER_PASSWORD_AUTH, ADMIN_USER_PASSWORD_AUTH and refresh tokens.
    The pool keeps AWS's default password policy.
    """
    idp = _idp(c)
    pool_id = idp.create_user_pool(PoolName=name)["UserPool"]["Id"]
    client_id = idp.create_user_pool_client(UserPoolId=pool_id, ClientName=client_name, ExplicitAuthFlows=svc.FLOWS)[
        "UserPoolClient"
    ]["ClientId"]
    if as_json:
        ui.print_json(dump(CreatedOut(pool_id, client_id, name)))
        return
    ui.success(f"Created user pool {name}")
    ui.kv([("user pool id", pool_id), ("client id", client_id)])
    ui.info(svc.POLICY_HINT)


@cognito.command(name="ls")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List user pools with their app clients and estimated user count."""
    idp = _idp(c)
    found = [
        PoolOut(
            p.id,
            p.name,
            [a.get("ClientName", "") for a in svc.app_clients(idp, p.id)],
            svc.user_count(idp, p.id),
        )
        for p in svc.pools(idp)
    ]
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["pool", "id", "clients", "users"],
        [[p.name, p.userPoolId, ", ".join(p.clients), p.users] for p in found],
        empty="No user pools.",
    )


@cognito.group(name="user")
def user_group():
    """Add users to a pool."""


@user_group.command(name="add")
@click.argument("pool", shell_complete=complete("userpool"))
@click.argument("email")
@click.option("--password", default=None, help=PASSWORD_HELP)
@click.option("--attr", "attrs", multiple=True, metavar="KEY=VALUE", help="Another user attribute (repeatable).")
@pass_ctx
@handle_errors
def user_add(c: Ctx, pool: str, email: str, password: str | None, attrs: tuple[str, ...]):
    """Add a confirmed user: no email is sent and the password is permanent.

    POOL is an id or a name; the user name is EMAIL, which is marked verified.
    """
    extra = parse_kv(attrs)
    idp = _idp(c)
    found = svc.resolve(idp, pool)
    secret = _password(password, confirm=True)
    svc.add_user(idp, found.id, email, secret, extra)
    ui.success(f"Added {email} to {found.name}")


@cognito.command(name="users")
@click.argument("pool", shell_complete=complete("userpool"))
@json_option
@pass_ctx
@handle_errors
def users(c: Ctx, pool: str, as_json: bool):
    """List a pool's users."""
    idp = _idp(c)
    found = svc.resolve(idp, pool)
    out = []
    for u in pages(idp, "list_users", "Users", UserPoolId=found.id):
        email = next((a["Value"] for a in u.get("Attributes", []) if a["Name"] == "email"), None)
        created = u.get("UserCreateDate")
        out.append(
            UserOut(
                u["Username"],
                u.get("UserStatus", ""),
                bool(u.get("Enabled", True)),
                email,
                created.isoformat() if created else None,
            )
        )
    if as_json:
        ui.print_json(dump(out))
        return
    ui.table(
        ["username", "email", "status", "enabled", "created"],
        [[u.username, u.email or "", u.status, u.enabled, (u.created or "")[:19].replace("T", " ")] for u in out],
        empty="No users.",
    )


@cognito.command(name="token")
@click.argument("pool", shell_complete=complete("userpool"))
@click.argument("user")
@click.option("--password", default=None, help=PASSWORD_HELP)
@click.option("--client", "client_ref", default=None, help="App client id or name (default: the pool's only client).")
@click.option("--export", "export", is_flag=True, help="Print COGNITO_*_TOKEN as shell variables, for eval.")
@json_option
@pass_ctx
@handle_errors
def token(c: Ctx, pool: str, user: str, password: str | None, client_ref: str | None, export: bool, as_json: bool):
    """Sign a user in and print its tokens.

    \b
      awsemu cognito token shop me@example.com
      eval "$(awsemu cognito token shop me@example.com --password 'Pw123456!' --export)"
      curl -H "Authorization: Bearer $COGNITO_ID_TOKEN" …
    """
    idp = _idp(c)
    found = svc.resolve(idp, pool)
    client_id = svc.default_client(idp, found, client_ref)
    secret = _password(password, confirm=False)
    result = svc.sign_in(idp, found, client_id, user, secret)
    out = TokenOut(
        result["IdToken"],
        result["AccessToken"],
        int(result.get("ExpiresIn", 0)),
        result.get("TokenType", "Bearer"),
        result.get("RefreshToken"),
    )
    if as_json:
        ui.print_json(dump(out))
    elif export:
        variables = {"COGNITO_ID_TOKEN": out.idToken, "COGNITO_ACCESS_TOKEN": out.accessToken}
        if out.refreshToken:
            variables["COGNITO_REFRESH_TOKEN"] = out.refreshToken
        click.echo(envvars.render(variables, envvars.detect_shell(), unset_real=False), nl=False)
    else:
        click.echo(f"id_token      {out.idToken}")
        click.echo(f"access_token  {out.accessToken}")
        click.echo(f"expires_in    {out.expiresIn}s")


@cognito.command(name="credentials")
@click.argument("pool", shell_complete=complete("userpool"))
@click.argument("user")
@click.option("--password", default=None, help=PASSWORD_HELP)
@click.option("--client", "client_ref", default=None, help="App client id or name (default: the pool's only client).")
@click.option("--export", "export", is_flag=True, help="Print AWS_ACCESS_KEY_ID… as shell variables, for eval.")
@json_option
@pass_ctx
@handle_errors
def credentials(
    c: Ctx, pool: str, user: str, password: str | None, client_ref: str | None, export: bool, as_json: bool
):
    """Sign a user in and exchange its token for temporary AWS credentials.

    The pool needs an identity pool that trusts it (`identity_pool: true` in a seed).

    \b
      awsemu cognito credentials shop me@example.com
      eval "$(awsemu cognito credentials shop me@example.com --password 'Pw123456!' --export)"
      aws sts get-caller-identity       # now acting as the pool's authenticated role
    """
    idp = _idp(c)
    found = svc.resolve(idp, pool)
    client_id = svc.default_client(idp, found, client_ref)
    result = svc.sign_in(idp, found, client_id, user, _password(password, confirm=False))
    out = svc.credentials(client("cognito-identity", c.port), found, result["IdToken"])
    if as_json:
        ui.print_json(dump(out))
    elif export:
        variables = {
            "AWS_ACCESS_KEY_ID": out.accessKeyId,
            "AWS_SECRET_ACCESS_KEY": out.secretKey,
            "AWS_SESSION_TOKEN": out.sessionToken,
        }
        click.echo(envvars.render(variables, envvars.detect_shell(), unset_real=False), nl=False)
    else:
        click.echo(f"AccessKeyId    {out.accessKeyId}")
        click.echo(f"SecretKey      {out.secretKey}")
        click.echo(f"SessionToken   {out.sessionToken}")
        click.echo(f"Expiration     {out.expiration or ''}")
