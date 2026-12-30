"""AWS Transfer Family (v0.18).

SFTP servers and users. Score 81.4%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _servers(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_servers", "Servers")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Transfer Family servers by id."""
    return sorted(s.get("ServerId", "") for s in _servers(c))


def details(port: int, name: str) -> Any:
    """The server by id."""
    c = clients.client("transfer", port)
    for s in _servers(c):
        if s.get("ServerId") == name:
            return s
    raise RuntimeErrorWithHint(f"no Transfer Family server '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:transfer:REGION:ACCOUNT:server/ID``."""
    if a.kind == "server" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Transfer Family server in {full}")


SERVICE = Service(
    name="transfer",
    alias="transfer-family",
    label="Transfer Family servers",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("server", names),
    completions={"server": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
