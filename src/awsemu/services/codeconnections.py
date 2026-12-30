"""AWS CodeConnections (v0.17).

Connections. CodeStar Connections score is 82.8%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _connections(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_connections", "Connections")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """CodeConnections connections by name."""
    return sorted(cn.get("ConnectionName", "") for cn in _connections(c))


def details(port: int, name: str) -> Any:
    """The connection by name."""
    c = clients.client("codeconnections", port)
    for cn in _connections(c):
        if cn.get("ConnectionName") == name:
            return cn
    raise RuntimeErrorWithHint(f"no CodeConnections connection '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:codestar-connections:REGION:ACCOUNT:connection/ID``."""
    if a.kind == "connection" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CodeConnections connection in {full}")


SERVICE = Service(
    name="codeconnections",
    alias="code-connections",
    label="CodeConnections connections",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("connection", names),
    completions={"connection": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
