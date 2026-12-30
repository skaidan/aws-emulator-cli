"""AWS Verified Permissions (v0.17).

Policy stores and policies. Cedar policy evaluation via ``awsemu avp check``.
Score 100%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _policy_stores(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_policy_stores", "policyStores")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Verified Permissions policy stores by id."""
    return sorted(ps.get("policyStoreId", "") for ps in _policy_stores(c))


def details(port: int, name: str) -> Any:
    """The policy store by id."""
    c = clients.client("verifiedpermissions", port)
    for ps in _policy_stores(c):
        if ps.get("policyStoreId") == name:
            return ps
    raise RuntimeErrorWithHint(f"no Verified Permissions policy store '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:verifiedpermissions:REGION:ACCOUNT:policy-store/ID``."""
    if a.kind == "policy-store" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Verified Permissions resource in {full}")


SERVICE = Service(
    name="verifiedpermissions",
    alias="avp",
    label="Verified Permissions policy stores",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("policy-store", names),
    completions={"policy-store": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
