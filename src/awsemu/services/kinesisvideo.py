"""Amazon Kinesis Video (v0.17).

Streams. Score 100%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _streams(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_streams", "StreamInfoList")


def names(c: Any) -> list[str]:
    """Kinesis Video streams by name."""
    return sorted(s.get("StreamName", "") for s in _streams(c))


def details(port: int, name: str) -> Any:
    """The stream by name."""
    c = clients.client("kinesisvideo", port)
    for s in _streams(c):
        if s.get("StreamName") == name:
            return s
    raise RuntimeErrorWithHint(f"no Kinesis Video stream '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:kinesisvideo:REGION:ACCOUNT:stream/NAME/ID``."""
    if a.kind == "stream" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Kinesis Video stream in {full}")


SERVICE = Service(
    name="kinesisvideo",
    label="Kinesis Video streams",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("stream", names),
    completions={"stream": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
