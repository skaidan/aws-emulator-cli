"""AWS Cloud Control API (v0.17).

A generic backend for describe and overview: any resource type it knows gets
listed without per-service code.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _resources(c: Any, type_name: str) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_resources", "ResourceDescriptors", TypeName=type_name)
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Cloud Control API resources across all known types."""
    out: list[str] = []
    for type_name in ("AWS::S3::Bucket", "AWS::SQS::Queue", "AWS::DynamoDB::Table"):
        for r in _resources(c, type_name):
            out.append(r.get("Identifier", ""))
    return sorted(out)


def details(port: int, name: str) -> Any:
    """Get a resource by identifier (best effort)."""
    c = clients.client("cloudcontrol", port)
    for type_name in ("AWS::S3::Bucket", "AWS::SQS::Queue", "AWS::DynamoDB::Table"):
        try:
            return c.get_resource(TypeName=type_name, Identifier=name)["ResourceDescription"]
        except Exception:
            continue
    raise RuntimeErrorWithHint(f"no Cloud Control resource '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """Cloud Control resources don't have stable ARNs; use the identifier."""
    raise UsageError(
        f"no Cloud Control ARN in {full}",
        "Use 'awsemu cloudcontrol get <identifier>' via awsemu call cloudcontrol GetResource.",
    )


SERVICE = Service(
    name="cloudcontrol",
    arn="cloudcontrolapi",
    label="Cloud Control API resources",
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
