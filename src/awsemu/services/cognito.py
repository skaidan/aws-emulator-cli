"""Amazon Cognito user pools: pools, their app clients and users."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import AwsemuError, UsageError
from ..grants import ensure_identity_role
from ..jsontypes import OPTIONAL
from . import COMPLETE_MAX, Service, clean, pages

if TYPE_CHECKING:
    from ..seeding import Report

PAGE = 60  # list_user_pools and list_user_pool_clients require a page size (60 is the most AWS allows)
FLOWS = ["ALLOW_USER_PASSWORD_AUTH", "ALLOW_REFRESH_TOKEN_AUTH", "ALLOW_ADMIN_USER_PASSWORD_AUTH"]
DEFAULT_CLIENT = "app"  # the client a seed's pool gets when it names none
IDENTITY_SUFFIX = "-ids"  # an identity pool made for a pool is called <pool>-ids, its role <pool>-authenticated
ROLE_SUFFIX = "-authenticated"
POLICY_HINT = "Passwords need 8 or more characters with upper and lower case, a number and a symbol (AWS's default)."


class CognitoError(AwsemuError):
    """A pool, client or user couldn't be found, or a sign-in needs more than a password."""


@dataclass
class PoolOut:
    """One pool in ``awsemu cognito ls --json``."""

    userPoolId: str
    name: str
    clients: list[str]  # the names of its app clients
    users: int  # the emulator's estimate


@dataclass
class CreatedOut:
    """``awsemu cognito pool create --json``."""

    userPoolId: str
    clientId: str
    name: str


@dataclass
class UserOut:
    """One user in ``awsemu cognito users --json``."""

    username: str
    status: str  # CONFIRMED, FORCE_CHANGE_PASSWORD…
    enabled: bool
    email: str | None = field(default=None, metadata=OPTIONAL)
    created: str | None = field(default=None, metadata=OPTIONAL)  # ISO 8601


@dataclass
class TokenOut:
    """``awsemu cognito token --json``."""

    idToken: str
    accessToken: str
    expiresIn: int  # seconds
    tokenType: str
    refreshToken: str | None = field(default=None, metadata=OPTIONAL)


@dataclass
class CredentialsOut:
    """``awsemu cognito credentials --json``: temporary AWS credentials for a signed-in user."""

    accessKeyId: str
    secretKey: str
    sessionToken: str
    identityId: str
    expiration: str | None = field(default=None, metadata=OPTIONAL)  # ISO 8601


@dataclass
class Pool:
    id: str
    name: str


def pools(c: Any) -> list[Pool]:
    return [Pool(p["Id"], p.get("Name", "")) for p in pages(c, "list_user_pools", "UserPools", MaxResults=PAGE)]


def names(c: Any) -> list[str]:
    return [p.name for p in pools(c)]


def resolve(c: Any, ref: str) -> Pool:
    """A pool by id, or by name when only one has it."""
    found = pools(c)
    for p in found:
        if p.id == ref:
            return p
    named = [p for p in found if p.name == ref]
    if len(named) > 1:
        raise UsageError(f"{len(named)} user pools are called '{ref}'", "Use the id: " + ", ".join(p.id for p in named))
    if not named:
        raise CognitoError(f"no user pool '{ref}'", "List them with 'awsemu cognito ls'.")
    return named[0]


def app_clients(c: Any, pool_id: str) -> list[dict[str, Any]]:
    return pages(c, "list_user_pool_clients", "UserPoolClients", UserPoolId=pool_id, MaxResults=PAGE)


def default_client(c: Any, pool: Pool, ref: str | None = None) -> str:
    """The id of the client named or numbered ``ref``, or of the pool's only client."""
    found = app_clients(c, pool.id)
    if ref:
        for a in found:
            if ref in (a["ClientId"], a.get("ClientName")):
                return str(a["ClientId"])
        raise CognitoError(f"{pool.name} has no client '{ref}'", "Clients: " + (_listing(found) or "none"))
    if len(found) == 1:
        return str(found[0]["ClientId"])
    if not found:
        raise CognitoError(f"{pool.name} has no clients", "Create one with 'awsemu cognito pool create'.")
    raise UsageError(f"{pool.name} has {len(found)} clients", "Say which with --client: " + _listing(found))


def _listing(found: list[dict[str, Any]]) -> str:
    return ", ".join(f"{a.get('ClientName', '')} ({a['ClientId']})" for a in found)


def ensure_pool(idp: Any, name: str) -> tuple[Pool, bool]:
    """The pool called ``name`` (created if none is), and whether it was created."""
    named = [p for p in pools(idp) if p.name == name]
    if len(named) > 1:
        raise UsageError(
            f"{len(named)} user pools are called '{name}'", "Use the id: " + ", ".join(p.id for p in named)
        )
    if named:
        return named[0], False
    return Pool(idp.create_user_pool(PoolName=name)["UserPool"]["Id"], name), True


def ensure_client(idp: Any, pool: Pool, name: str) -> tuple[str, bool]:
    """The id of the pool's app client ``name`` (created, with no secret, if none is), and whether it was created."""
    for a in app_clients(idp, pool.id):
        if a.get("ClientName") == name:
            return str(a["ClientId"]), False
    made = idp.create_user_pool_client(UserPoolId=pool.id, ClientName=name, ExplicitAuthFlows=FLOWS)
    return str(made["UserPoolClient"]["ClientId"]), True


def add_user(idp: Any, pool_id: str, email: str, password: str, attrs: dict[str, str] | None = None) -> None:
    """A confirmed user: no email is sent, the email is verified and the password permanent."""
    attributes = {"email": email, "email_verified": "true", **(attrs or {})}
    idp.admin_create_user(
        UserPoolId=pool_id,
        Username=email,
        UserAttributes=[{"Name": k, "Value": v} for k, v in attributes.items()],
        MessageAction="SUPPRESS",
    )
    try:
        idp.admin_set_user_password(UserPoolId=pool_id, Username=email, Password=password, Permanent=True)
    except Exception:
        idp.admin_delete_user(UserPoolId=pool_id, Username=email)  # don't leave a user nobody can sign in as
        raise


def user_exists(idp: Any, pool_id: str, username: str) -> bool:
    try:
        idp.admin_get_user(UserPoolId=pool_id, Username=username)
    except client_error() as exc:
        if not is_error(exc, "UserNotFound"):
            raise
        return False
    return True


def sign_in(idp: Any, pool: Pool, client_id: str, user: str, password: str) -> dict[str, Any]:
    """The ``AuthenticationResult`` of signing ``user`` in with its password."""
    resp = idp.admin_initiate_auth(
        UserPoolId=pool.id,
        ClientId=client_id,
        AuthFlow="ADMIN_USER_PASSWORD_AUTH",
        AuthParameters={"USERNAME": user, "PASSWORD": password},
    )
    result = resp.get("AuthenticationResult")
    if not result:
        challenge = resp.get("ChallengeName", "an unknown challenge")
        raise CognitoError(
            f"{user} must answer {challenge} before it gets tokens",
            "Users from 'awsemu cognito user add' have a permanent password and no challenge.",
        )
    return dict(result)


def provider_name(pool_id: str) -> str:
    """How an identity pool names a user pool: ``cognito-idp.REGION.amazonaws.com/POOLID``."""
    return f"cognito-idp.{pool_id.split('_')[0]}.amazonaws.com/{pool_id}"


def identity_pool_for(ci: Any, pool_id: str) -> str | None:
    """The id of an identity pool that trusts ``pool_id``, if there is one."""
    for p in pages(ci, "list_identity_pools", "IdentityPools", MaxResults=PAGE):
        described = ci.describe_identity_pool(IdentityPoolId=p["IdentityPoolId"])
        if any(x.get("ProviderName") == provider_name(pool_id) for x in described.get("CognitoIdentityProviders", [])):
            return str(p["IdentityPoolId"])
    return None


def credentials(ci: Any, pool: Pool, id_token: str) -> CredentialsOut:
    """Temporary AWS credentials for the user ``id_token`` belongs to, from the identity pool that trusts ``pool``."""
    identity_pool = identity_pool_for(ci, pool.id)
    if not identity_pool:
        raise CognitoError(
            f"no identity pool trusts {pool.name}", "Add `identity_pool: true` to the pool in your seed and apply it."
        )
    logins = {provider_name(pool.id): id_token}
    identity = ci.get_id(IdentityPoolId=identity_pool, Logins=logins)["IdentityId"]
    got = ci.get_credentials_for_identity(IdentityId=identity, Logins=logins)["Credentials"]
    expires = got.get("Expiration")
    return CredentialsOut(
        got["AccessKeyId"],
        got["SecretKey"],
        got["SessionToken"],
        identity,
        expires.isoformat() if hasattr(expires, "isoformat") else (str(expires) if expires else None),
    )


def user_count(c: Any, pool_id: str) -> int:
    return int(c.describe_user_pool(UserPoolId=pool_id)["UserPool"].get("EstimatedNumberOfUsers") or 0)


def details(port: int, name: str) -> Any:
    c = clients.client("cognito-idp", port)
    pool = resolve(c, name)
    described = clean(c.describe_user_pool(UserPoolId=pool.id))["UserPool"]
    return {
        "UserPool": {
            k: described[k] for k in ("Id", "Name", "CreationDate", "EstimatedNumberOfUsers") if k in described
        },
        "Clients": [
            {"ClientId": a["ClientId"], "ClientName": a.get("ClientName", "")} for a in app_clients(c, pool.id)
        ],
    }


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:cognito-idp:REGION:ACCOUNT:userpool/POOLID``."""
    if a.kind != "userpool" or not a.rest:
        raise CognitoError(f"no user pool in {full}", "Use arn:aws:cognito-idp:REGION:ACCOUNT:userpool/POOLID.")
    return details(port, a.rest)


def _completions(c: Any, incomplete: str) -> list[str]:
    found = pages(c, "list_user_pools", "UserPools", cap=COMPLETE_MAX, MaxResults=PAGE)
    return [v for p in found for v in (p["Id"], p.get("Name", "")) if v]


def _seed_password(user: dict[str, Any]) -> str:
    if "password" in user:
        return str(user["password"])
    name = user["password_env"]
    value = os.environ.get(name)
    if not value:
        raise CognitoError(f"{name} isn't set", f"Export it with the password of {user['email']} and apply again.")
    return value


def _apply_user(idp: Any, pool: Pool, user: dict[str, Any]) -> str:
    """Create a confirmed user, or set the password (and attributes) of one that exists: 'created' or 'updated'."""
    email = user["email"]
    password = _seed_password(user)
    attrs = {k: str(v) for k, v in (user.get("attributes") or {}).items()}
    if not user_exists(idp, pool.id, email):
        add_user(idp, pool.id, email, password, attrs)
        return "created"
    idp.admin_set_user_password(UserPoolId=pool.id, Username=email, Password=password, Permanent=True)
    if attrs:
        idp.admin_update_user_attributes(
            UserPoolId=pool.id, Username=email, UserAttributes=[{"Name": k, "Value": v} for k, v in attrs.items()]
        )
    return "updated"


def _trusted(providers: list[dict[str, Any]]) -> set[tuple[str, str]]:
    return {(p["ProviderName"], p["ClientId"]) for p in providers}


def _apply_identity_pool(idp: Any, ci: Any, iam: Any, pool: Pool) -> tuple[str, str]:
    """An identity pool ``<pool>-ids`` trusting every client of the pool, and its role ``<pool>-authenticated``."""
    name, role_name = pool.name + IDENTITY_SUFFIX, pool.name + ROLE_SUFFIX
    providers = [
        {"ProviderName": provider_name(pool.id), "ClientId": a["ClientId"], "ServerSideTokenCheck": False}
        for a in app_clients(idp, pool.id)
    ]
    found = next(
        (
            p
            for p in pages(ci, "list_identity_pools", "IdentityPools", MaxResults=PAGE)
            if p["IdentityPoolName"] == name
        ),
        None,
    )
    changed = False
    if found:
        identity_pool = str(found["IdentityPoolId"])
        current = ci.describe_identity_pool(IdentityPoolId=identity_pool)
        if _trusted(current.get("CognitoIdentityProviders", [])) != _trusted(providers):
            ci.update_identity_pool(
                IdentityPoolId=identity_pool,
                IdentityPoolName=name,
                AllowUnauthenticatedIdentities=bool(current.get("AllowUnauthenticatedIdentities")),
                CognitoIdentityProviders=providers,
            )
            changed = True
    else:
        identity_pool = str(
            ci.create_identity_pool(
                IdentityPoolName=name, AllowUnauthenticatedIdentities=False, CognitoIdentityProviders=providers
            )["IdentityPoolId"]
        )
    role = ensure_identity_role(iam, role_name, identity_pool, f"Authenticated users of {name}")
    if ci.get_identity_pool_roles(IdentityPoolId=identity_pool).get("Roles", {}).get("authenticated") != role:
        ci.set_identity_pool_roles(IdentityPoolId=identity_pool, Roles={"authenticated": role})
        changed = True
    return ("created" if not found else "updated" if changed else "unchanged"), f"role {role_name}"


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Pools, clients and users by name; a user that exists gets its password (and attributes) set again."""
    idp = clients.client("cognito-idp", port)
    for entry in seed.section("user_pools"):
        name = entry["name"]
        try:
            pool, made = ensure_pool(idp, name)
            report.add("user pool", name, "created" if made else "unchanged")
        except Exception as exc:
            report.add("user pool", name, "failed", clients.describe_error(exc))
            continue
        for client_name in entry.get("clients") or [DEFAULT_CLIENT]:
            try:
                _, made = ensure_client(idp, pool, client_name)
                report.add("user pool client", f"{name}/{client_name}", "created" if made else "unchanged")
            except Exception as exc:
                report.add("user pool client", f"{name}/{client_name}", "failed", clients.describe_error(exc))
        for user in entry.get("users") or []:
            try:
                report.add("user", f"{name}/{user['email']}", _apply_user(idp, pool, user))
            except Exception as exc:
                report.add("user", f"{name}/{user['email']}", "failed", clients.describe_error(exc))
        if entry.get("identity_pool"):
            ids = name + IDENTITY_SUFFIX
            try:
                ci, iam = clients.client("cognito-identity", port), clients.client("iam", port)
                result, detail = _apply_identity_pool(idp, ci, iam, pool)
                report.add("identity pool", ids, result, detail)
            except Exception as exc:
                report.add("identity pool", ids, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    """Pools with their clients and identity_pool if one trusts them.

    Users aren't exported: their passwords can't be read, so a restored snapshot couldn't sign them in.
    """
    idp, ci = clients.client("cognito-idp", port), clients.client("cognito-identity", port)
    out: list[dict[str, Any]] = []
    for p in pools(idp):
        if any(e["name"] == p.name for e in out):
            opts.notes.append(f"skipped user pool {p.id} (another pool is also called {p.name})")
            continue
        entry: dict[str, Any] = {"name": p.name}
        found = list(dict.fromkeys(a.get("ClientName", "") for a in app_clients(idp, p.id)))
        if found and found != [DEFAULT_CLIENT]:
            entry["clients"] = found
        users = len(pages(idp, "list_users", "Users", UserPoolId=p.id))
        if users:
            opts.notes.append(
                f"skipped {users} user(s) of {p.name} (passwords can't be read; list them under 'users:' "
                "with 'password' or 'password_env')"
            )
        if identity_pool_for(ci, p.id):
            entry["identity_pool"] = True
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Cognito user pools are not imported from real accounts (users are personal data)."""
    return []


SERVICE = Service(
    name="cognito-idp",
    label="User pools",
    names=names,
    details=details,
    describe=describe,
    alias="cognito",
    completions={"userpool": _completions},
    seed_section="user_pools",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={
        "watch": "pools change rarely: nothing to watch",
        "cost": "Cognito requests aren't priced yet",
    },
)
