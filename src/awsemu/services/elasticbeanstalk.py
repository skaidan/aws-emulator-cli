"""AWS Elastic Beanstalk (v0.17).

Applications and environments. Overview/describe and seeds.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _applications(c: Any) -> list[dict[str, Any]]:
    return pages(c, "describe_applications", "Applications")


def names(c: Any) -> list[str]:
    """Elastic Beanstalk applications by name."""
    return sorted(a.get("ApplicationName", "") for a in _applications(c))


def details(port: int, name: str) -> Any:
    """The application by name."""
    c = clients.client("elasticbeanstalk", port)
    for a in _applications(c):
        if a.get("ApplicationName") == name:
            return a
    raise RuntimeErrorWithHint(
        f"no Elastic Beanstalk application '{name}'", "List them with 'awsemu elastic-beanstalk ls'."
    )


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:elasticbeanstalk:REGION:ACCOUNT:application/NAME``."""
    if a.kind == "application" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Elastic Beanstalk application in {full}")


SERVICE = Service(
    name="elasticbeanstalk",
    alias="elastic-beanstalk",
    label="Elastic Beanstalk applications",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("application", names),
    completions={"application": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
