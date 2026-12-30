"""AWS IAM Identity Center (v0.17).

Permission sets and instances. Score: SSO admin 92.1%, Identity Store 100%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _instances(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_instances", "Instances")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """IAM Identity Center instances by ARN."""
    return sorted(i.get("InstanceArn", "") for i in _instances(c))


def details(port: int, name: str) -> Any:
    """The instance by ARN."""
    c = clients.client("sso-admin", port)
    for i in _instances(c):
        if i.get("InstanceArn") == name:
            return i
    raise RuntimeErrorWithHint(f"no IAM Identity Center instance '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:sso:::instance/ID``."""
    if a.kind == "instance" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no IAM Identity Center instance in {full}")


SERVICE = Service(
    name="sso-admin",
    alias="identity-center",
    label="IAM Identity Center instances",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("instance", names),
    completions={"instance": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
