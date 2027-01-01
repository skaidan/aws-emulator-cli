"""AWS AppSync: GraphQL APIs, schemas and resolvers (v0.16)."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Cost for AppSync operations."""
    op = call.get("operation", "")
    # GraphQL operations (query, mutation, subscription) - $4.00 per million requests
    if op in ("GraphQL", "StartSchemaCreation", "GetSchemaCreationStatus"):
        return [("appsync.request", 1)]
    # Control plane operations (API management) - free
    if op in ("CreateGraphqlApi", "GetGraphqlApi", "ListGraphqlApis", "UpdateGraphqlApi", "DeleteGraphqlApi",
              "CreateApiKey", "GetApiKey", "ListApiKeys", "DeleteApiKey", "UpdateApiKey",
              "CreateDataSource", "GetDataSource", "ListDataSources", "UpdateDataSource", "DeleteDataSource",
              "CreateResolver", "GetResolver", "ListResolvers", "UpdateResolver", "DeleteResolver",
              "CreateFunctionConfiguration", "GetFunctionConfiguration", "ListFunctionConfigurations",
              "UpdateFunctionConfiguration", "DeleteFunctionConfiguration",
              "CreateType", "GetType", "ListTypes", "UpdateType", "DeleteType",
              "CreateApiCache", "GetApiCache", "ListApiCaches", "UpdateApiCache", "DeleteApiCache",
              "FlushApiCache", "StartSchemaMerge", "GetSchemaMergeStatus",
              "AssociateApi", "DisassociateApi", "ListAssociatedApis",
              "CreateDomainName", "GetDomainName", "ListDomainNames", "DeleteDomainName",
              "TagResource", "UntagResource", "ListTagsForResource"):
        return []
    return []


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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """GraphQL APIs by name: created once, never changed or deleted."""
    c = clients.client("appsync", port)
    for entry in seed.section("appsync_apis"):
        name = entry["name"]
        try:
            existing = next((a for a in _summaries(c) if a["name"] == name), None)
            if existing:
                report.add("appsync api", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("authentication_type"):
                args["authenticationType"] = entry["authentication_type"]
            c.create_graphql_api(**args)
            report.add("appsync api", name, "created")
        except Exception as exc:
            report.add("appsync api", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``appsync_apis`` from the emulator: APIs only (schemas/resolvers left out for now)."""
    out: list[dict[str, Any]] = []
    for a in _summaries(c):
        entry: dict[str, Any] = {"name": a["name"]}
        if a.get("authenticationType"):
            entry["authentication_type"] = a["authenticationType"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("appsync", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Not yet: AppSync APIs are not imported from real accounts."""
    return []


SERVICE = Service(
    name="appsync",
    label="AppSync GraphQL APIs",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("api", names),
    completions={"api": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="appsync_apis",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
