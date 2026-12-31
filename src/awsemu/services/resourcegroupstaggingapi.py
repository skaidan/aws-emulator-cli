"""AWS Resource Groups Tagging API (v0.17).

Every resource with a tag across services, and tags checked by seed apply.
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
    """All tagged resource ARNs across services."""
    try:
        resp = c.get_resources()
        return sorted(r.get("ResourceARN", "") for r in resp.get("ResourceTagMappingList", []))
    except Exception:
        return []


def details(port: int, name: str) -> Any:
    """Get tags for a resource ARN."""
    c = clients.client("resourcegroupstaggingapi", port)
    return c.get_resources(ResourceARNList=[name])


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:tagging::RESOURCE`` - not a real ARN format; use the resource ARN directly."""
    raise UsageError(
        f"no Tagging API ARN in {full}",
        "Use 'awsemu tags' to list all tagged resources, or 'awsemu call resourcegroupstaggingapi GetResources'.",
    )


SERVICE = Service(
    name="resourcegroupstaggingapi",
    alias="tags",
    arn="resource-groups",
    label="Resource Groups Tagging API",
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
