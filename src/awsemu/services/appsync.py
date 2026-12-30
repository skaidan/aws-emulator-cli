"""AWS AppSync: GraphQL APIs, schemas and resolvers (v0.16, first service).

Only the registry hooks exist here; the ``awsemu appsync`` commands
(``ls``, ``query``) and seed support are added on top of this registration.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def _summaries(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_graphql_apis", "graphqlApis")


def _id(api: dict[str, Any]) -> str:
    return str(api["apiId"])


def names(c: Any) -> list[str]:
    """The API names; the apiId where two APIs share a name."""
    return unique_names([(a["name"], _id(a)) for a in _summaries(c)])


def details(port: int, name: str) -> Any:
    """The GraphQL API by name or id, as AppSync describes it."""
    c = clients.client("appsync", port)
    for a in _summaries(c):
        if name in (a["name"], _id(a)):
            return c.get_graphql_api(apiId=_id(a))["graphqlApi"]
    raise RuntimeErrorWithHint(f"no AppSync API '{name}'", "List them with 'awsemu overview -s appsync'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:appsync:REGION:ACCOUNT:apis/ID``."""
    if a.kind == "apis" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no AppSync API in {full}", "Use arn:aws:appsync:REGION:ACCOUNT:apis/ID.")


SERVICE = Service(
    name="appsync",
    label="AppSync GraphQL APIs",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("api", names),
    completions={"api": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet: AppSync APIs, schemas and resolvers are planned for v0.16 seeds",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
