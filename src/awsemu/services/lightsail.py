"""AWS Lightsail (v0.18).

Instances and resources. Score 89.2%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _instances(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "get_instances", "instances")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Lightsail instances by name."""
    return sorted(i.get("name", "") for i in _instances(c))


def details(port: int, name: str) -> Any:
    """The instance by name."""
    c = clients.client("lightsail", port)
    for i in _instances(c):
        if i.get("name") == name:
            return i
    raise RuntimeErrorWithHint(f"no Lightsail instance '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:lightsail:REGION:ACCOUNT:Instance/NAME``."""
    if a.kind == "instance" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Lightsail instance in {full}")


SERVICE = Service(
    name="lightsail",
    label="Lightsail instances",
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
