"""AWS Private CA (v0.17).

Certificate authorities. Score 99.3%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _certificate_authorities(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_certificate_authorities", "CertificateAuthorities")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Private CA certificate authorities by ARN."""
    return sorted(ca.get("Arn", "") for ca in _certificate_authorities(c))


def details(port: int, name: str) -> Any:
    """The certificate authority by ARN."""
    c = clients.client("acm-pca", port)
    for ca in _certificate_authorities(c):
        if ca.get("Arn") == name:
            return ca
    raise RuntimeErrorWithHint(f"no Private CA '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:acm-pca:REGION:ACCOUNT:certificate-authority/ID``."""
    if a.kind == "certificate-authority" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Private CA in {full}")


SERVICE = Service(
    name="acm-pca",
    alias="private-ca",
    label="Private CA certificate authorities",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("certificate-authority", names),
    completions={"certificate-authority": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
