"""AWS WAFv2 (v0.17).

Web ACLs, rule groups and IP sets. Overview/describe and seeds.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _web_acls(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_web_acls", "WebACLs")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """WAFv2 web ACLs by name."""
    return sorted(w.get("Name", "") for w in _web_acls(c))


def details(port: int, name: str) -> Any:
    """The web ACL by name."""
    c = clients.client("wafv2", port)
    for w in _web_acls(c):
        if w.get("Name") == name:
            return w
    raise RuntimeErrorWithHint(f"no WAFv2 web ACL '{name}'", "List them with 'awsemu wafv2 ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:wafv2:REGION:ACCOUNT:regional/webacl/NAME/ID``."""
    if a.kind == "webacl" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no WAFv2 resource in {full}")


SERVICE = Service(
    name="wafv2",
    label="WAFv2 web ACLs",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("webacl", names),
    completions={"webacl": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
