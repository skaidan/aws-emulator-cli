"""Amazon Cognito user pools: pools, their app clients and users."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .. import clients
from ..arns import Arn
from ..errors import AwsemuError, UsageError
from ..jsontypes import OPTIONAL
from . import COMPLETE_MAX, Service, clean, pages

PAGE = 60  # list_user_pools and list_user_pool_clients require a page size (60 is the most AWS allows)
FLOWS = ["ALLOW_USER_PASSWORD_AUTH", "ALLOW_REFRESH_TOKEN_AUTH", "ALLOW_ADMIN_USER_PASSWORD_AUTH"]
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


SERVICE = Service(
    name="cognito-idp",
    label="User pools",
    names=names,
    details=details,
    describe=describe,
    alias="cognito",
    completions={"userpool": _completions},
    missing={
        "watch": "pools change rarely: nothing to watch",
        "apply": "seeds: next PR",
        "export": "seeds: next PR",
        "seed_import": "seeds: next PR",
        "cost": "Cognito requests aren't priced yet",
    },
)
