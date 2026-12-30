"""AWS Network Firewall (v0.18).

Firewalls and firewall policies. Score 88.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _firewalls(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_firewalls", "Firewalls")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Network Firewall firewalls by name."""
    return sorted(f.get("FirewallName", "") for f in _firewalls(c))


def details(port: int, name: str) -> Any:
    """The firewall by name."""
    c = clients.client("network-firewall", port)
    for f in _firewalls(c):
        if f.get("FirewallName") == name:
            return f
    raise RuntimeErrorWithHint(f"no Network Firewall firewall '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:network-firewall:REGION:ACCOUNT:firewall/NAME``."""
    if a.kind == "firewall" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Network Firewall firewall in {full}")


SERVICE = Service(
    name="network-firewall",
    alias="network-firewall",
    label="Network Firewall firewalls",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("firewall", names),
    completions={"firewall": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
