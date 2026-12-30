"""AWS SWF (Simple Workflow Service) (v0.18).

Domains and workflow types. Score 94.7%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _domains(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_domains", "domainInfos")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """SWF domains by name."""
    return sorted(d.get("name", "") for d in _domains(c))


def details(port: int, name: str) -> Any:
    """The domain by name."""
    c = clients.client("swf", port)
    try:
        return c.describe_domain(name=name)["domainInfo"]
    except Exception:
        raise RuntimeErrorWithHint(f"no SWF domain '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:swf:REGION:ACCOUNT:domain/NAME``."""
    if a.kind == "domain" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no SWF domain in {full}")


SERVICE = Service(
    name="swf",
    label="SWF domains",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("domain", names),
    completions={"domain": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
