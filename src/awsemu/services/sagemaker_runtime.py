"""Amazon SageMaker runtime (v0.18).

Endpoints and models. Score 90.4%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _endpoints(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_endpoints", "Endpoints")


def names(c: Any) -> list[str]:
    """SageMaker endpoints by name."""
    return sorted(e.get("EndpointName", "") for e in _endpoints(c))


def details(port: int, name: str) -> Any:
    """The endpoint by name."""
    c = clients.client("sagemaker", port)
    for e in _endpoints(c):
        if e.get("EndpointName") == name:
            return e
    raise RuntimeErrorWithHint(f"no SageMaker endpoint '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:sagemaker:REGION:ACCOUNT:endpoint/NAME``."""
    if a.kind == "endpoint" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no SageMaker endpoint in {full}")


SERVICE = Service(
    name="sagemaker",
    alias="sagemaker-runtime",
    label="SageMaker runtime endpoints",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("endpoint", names),
    completions={"endpoint": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
