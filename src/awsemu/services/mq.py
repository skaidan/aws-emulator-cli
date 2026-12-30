"""Amazon MQ (v0.17).

Brokers. Score 77.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _brokers(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_brokers", "BrokerSummaries")


def names(c: Any) -> list[str]:
    """Amazon MQ brokers by name."""
    return sorted(b.get("BrokerName", "") for b in _brokers(c))


def details(port: int, name: str) -> Any:
    """The broker by name."""
    c = clients.client("mq", port)
    for b in _brokers(c):
        if b.get("BrokerName") == name:
            return b
    raise RuntimeErrorWithHint(f"no Amazon MQ broker '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:mq:REGION:ACCOUNT:broker:NAME``."""
    if a.kind == "broker" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Amazon MQ broker in {full}")


SERVICE = Service(
    name="mq",
    label="Amazon MQ brokers",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("broker", names),
    completions={"broker": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
