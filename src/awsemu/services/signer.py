"""AWS Signer (v0.18).

Signing profiles and jobs. Score 91.8%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _signing_profiles(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_signing_profiles", "signingProfiles")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Signer signing profiles by name."""
    return sorted(p.get("profileName", "") for p in _signing_profiles(c))


def details(port: int, name: str) -> Any:
    """The signing profile by name."""
    c = clients.client("signer", port)
    for p in _signing_profiles(c):
        if p.get("profileName") == name:
            return p
    raise RuntimeErrorWithHint(f"no Signer signing profile '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:signer:REGION:ACCOUNT:/signing-profiles/NAME``."""
    if a.kind == "signing-profiles" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Signer signing profile in {full}")


SERVICE = Service(
    name="signer",
    label="Signer signing profiles",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("signing-profile", names),
    completions={"signing-profile": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
