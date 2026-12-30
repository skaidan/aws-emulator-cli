"""AWS CloudTrail (v0.17).

Show the management events the emulator records, next to the proxy's calls.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _trails(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_trails", "trailList")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """CloudTrail trails by name."""
    return sorted(t.get("Name", "") for t in _trails(c))


def details(port: int, name: str) -> Any:
    """The trail by name."""
    c = clients.client("cloudtrail", port)
    for t in _trails(c):
        if t.get("Name") == name:
            try:
                return c.describe_trails(trailNameList=[name])["trailList"][0]
            except Exception:
                return t
    raise RuntimeErrorWithHint(f"no CloudTrail trail '{name}'", "List them with 'awsemu cloudtrail ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:cloudtrail:REGION:ACCOUNT:trail/NAME``."""
    if a.kind == "trail" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CloudTrail trail in {full}", "Use arn:aws:cloudtrail:REGION:ACCOUNT:trail/NAME.")


SERVICE = Service(
    name="cloudtrail",
    label="CloudTrail trails",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("trail", names),
    completions={"trail": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
