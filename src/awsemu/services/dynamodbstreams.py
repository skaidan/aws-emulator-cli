"""AWS DynamoDB Streams (v0.17).

Change records a table emits. Part of the existing ``ddb`` group.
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
    """DynamoDB Streams has no listable control-plane resources at top level."""
    return []


def details(port: int, name: str) -> Any:
    """Describe a stream by table ARN or stream ARN."""
    c = clients.client("dynamodbstreams", port)
    try:
        return c.describe_stream(StreamArn=name)["StreamDescription"]
    except Exception:
        raise RuntimeErrorWithHint(f"no DynamoDB Stream '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:dynamodbstreams:REGION:ACCOUNT:table/NAME/stream/ID``."""
    if a.kind == "table" and a.rest:
        c = clients.client("dynamodbstreams", port)
        return c.describe_stream(StreamArn=full)["StreamDescription"]
    raise UsageError(f"no DynamoDB Stream in {full}")


SERVICE = Service(
    name="dynamodbstreams",
    alias="ddb-streams",
    arn="dynamodb",
    label="DynamoDB Streams",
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
