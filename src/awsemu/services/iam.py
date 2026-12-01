"""AWS IAM: roles, users and policies (the emulator doesn't enforce them)."""

from __future__ import annotations

from typing import Any

from .. import clients, errors
from . import Service, pages
from ..arns import Arn


def roles(c: Any) -> list[str]:
    return pages(c, "list_roles", "Roles", "RoleName")


def details(port: int, name: str) -> Any:
    return clients.client("iam", port).get_role(RoleName=name)["Role"]


def describe(a: Arn, port: int, full: str) -> Any:
    iam = clients.client("iam", port)
    name = a.rest.rsplit("/", 1)[-1]
    if a.kind == "role":
        return iam.get_role(RoleName=name)["Role"]
    if a.kind == "user":
        return iam.get_user(UserName=name)["User"]
    if a.kind == "policy":
        return iam.get_policy(PolicyArn=f"arn:aws:iam::{a.account}:{a.resource}")["Policy"]
    raise errors.AwsemuError(f"IAM resource type '{a.kind}' isn't supported by describe")


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    return []  # IAM has no request charge


SERVICE = Service(
    name="iam",
    label="IAM roles",
    names=roles,
    details=details,
    describe=describe,
    missing={
        "watch": "roles change rarely; `awsemu lambda deploy` creates the one it needs",
        "completions": "no command takes a role name",
        "apply": "seeds have no IAM section: `functions` create the role they need",
        "export": "seeds have no IAM section: `functions` create the role they need",
        "seed_import": "seeds have no IAM section: `functions` create the role they need",
    },
    cost=cost,
)
