"""AWS Lambda MicroVMs (v0.18).

MicroVMs and their images. Score 96.2%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot

if TYPE_CHECKING:
    from ..seeding import Report


def names(c: Any) -> list[str]:
    """Lambda MicroVMs has no listable control-plane resources at top level."""
    return []


def details(port: int, name: str) -> Any:
    """MicroVM details by name."""
    c = clients.client("lambda", port)
    try:
        return c.get_function(FunctionName=name)["Configuration"]
    except Exception:
        raise RuntimeErrorWithHint(f"no Lambda MicroVM '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:lambda:REGION:ACCOUNT:function:NAME``."""
    if a.kind == "function" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Lambda MicroVM in {full}")


SERVICE = Service(
    name="lambda-microvms",
    alias="lambda-microvms",
    arn="lambda",
    label="Lambda MicroVMs",
    names=names,
    details=details,
    describe=describe,
    seed_section="not yet",
    missing={
        "watch": "not yet",
        "completions": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
