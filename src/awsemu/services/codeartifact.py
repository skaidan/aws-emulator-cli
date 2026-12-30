"""AWS CodeArtifact (v0.17).

Domains and repositories.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _domains(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_domains", "domains")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """CodeArtifact domains by name."""
    return sorted(d.get("name", "") for d in _domains(c))


def details(port: int, name: str) -> Any:
    """The domain by name."""
    c = clients.client("codeartifact", port)
    for d in _domains(c):
        if d.get("name") == name:
            return d
    raise RuntimeErrorWithHint(f"no CodeArtifact domain '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:codeartifact:REGION:ACCOUNT:domain/NAME``."""
    if a.kind == "domain" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CodeArtifact domain in {full}")


SERVICE = Service(
    name="codeartifact",
    label="CodeArtifact domains",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("domain", names),
    completions={"domain": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
