"""AWS Security Token Service (STS) (v0.17).

whoami (GetCallerIdentity) and assume ROLE (AssumeRole) that exports temporary
credentials, to test code that assumes roles. The emulator doesn't enforce IAM,
so say what that does and doesn't prove.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint
from . import COMPLETE_MAX, Service, names_snapshot

if TYPE_CHECKING:
    from ..seeding import Report


def names(c: Any) -> list[str]:
    """STS has no listable control-plane resources; returns the caller identity."""
    return []


def details(port: int, name: str) -> Any:
    """The caller identity from GetCallerIdentity."""
    c = clients.client("sts", port)
    return c.get_caller_identity()


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:sts::ACCOUNT:assumed-role/ROLE/SESSION`` or ``…/user/USER``."""
    if a.kind == "assumed-role" and a.rest:
        c = clients.client("sts", port)
        return c.get_caller_identity()
    raise RuntimeErrorWithHint(
        f"no STS resource in {full}", "Use 'awsemu sts whoami' for the caller identity."
    )


SERVICE = Service(
    name="sts",
    label="STS caller identity",
    names=names,
    details=details,
    describe=describe,
    seed_section="not yet",
    missing={
        "watch": "STS is a single caller identity, not a listable resource",
        "completions": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
