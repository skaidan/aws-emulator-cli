"""AWS OpenSearch and OpenSearch Serverless (v0.16, placeholder).

Only the control plane is registered here (domains and collections). The roadmap
says: find out whether the emulator serves the search data plane (index, search)
or only the control plane, and say so; only then add ``awsemu search query``.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def _domains(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_domain_names", "DomainNames")


def _collections(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_collections", "collectionSummaries")
    except Exception:
        # OpenSearch Serverless may not exist in this emulator build.
        return []


def names(c: Any) -> list[str]:
    """OpenSearch domains and OpenSearch Serverless collections."""
    pairs: list[tuple[str, str]] = []
    for d in _domains(c):
        pairs.append((d.get("DomainName", d.get("name", "")), str(d.get("DomainName", d.get("name", "")))))
    for col in _collections(c):
        pairs.append((str(col.get("name", "")), str(col.get("name", ""))))
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The domain or collection by name."""
    c = clients.client("opensearch", port)
    for d in _domains(c):
        if d.get("DomainName") == name:
            try:
                return c.describe_domain(DomainName=name)["DomainStatus"]
            except Exception:
                return d
    try:
        for col in _collections(c):
            if col.get("name") == name:
                return c.describe_collection(name=name)["collectionDetails"][0]
    except Exception:
        pass
    raise RuntimeErrorWithHint(f"no OpenSearch domain or collection '{name}'", "List them with 'awsemu opensearch ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:es:REGION:ACCOUNT:domain/NAME`` or ``…/collection/NAME``."""
    if a.kind == "domain" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no OpenSearch domain in {full}", "Use arn:aws:es:REGION:ACCOUNT:domain/NAME.")


SERVICE = Service(
    name="opensearch",
    label="OpenSearch domains and collections",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("domain", names),
    completions={"domain": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet: domains and collections planned for v0.16 seeds",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
