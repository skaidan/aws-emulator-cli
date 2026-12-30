"""AWS Config (v0.17).

Configuration recorders and rules. Score 90.9%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _configuration_recorders(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "describe_configuration_recorders", "ConfigurationRecorders")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Config configuration recorders by name."""
    return sorted(r.get("name", "") for r in _configuration_recorders(c))


def details(port: int, name: str) -> Any:
    """The recorder by name."""
    c = clients.client("config", port)
    for r in _configuration_recorders(c):
        if r.get("name") == name:
            return r
    raise RuntimeErrorWithHint(f"no Config recorder '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:config:REGION:ACCOUNT:config-rule/NAME``."""
    if a.kind == "config-rule" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Config resource in {full}")


SERVICE = Service(
    name="config",
    label="Config configuration recorders",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("recorder", names),
    completions={"recorder": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
