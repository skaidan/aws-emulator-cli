"""``awsemu appsync``: AppSync GraphQL APIs (v0.16)."""

from __future__ import annotations

import json

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import appsync as svc


@click.group()
def appsync():
    """AppSync: GraphQL APIs, schemas and resolvers."""


@appsync.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List GraphQL APIs and their ids.

    The names come from the emulator's control plane (``ListGraphqlApis``).
    Schemas, resolvers and data-plane queries are not yet emulated; use
    ``awsemu call appsync ...`` for anything beyond listing.
    """
    found = svc.names(client("appsync", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["GraphQL API"],
        [[n] for n in found],
        empty="No AppSync APIs. Add some under 'apisync:' in a seed.",
    )


@appsync.command(name="query")
@click.argument("api", shell_complete=complete("appsync-api"))
@click.argument("query")
@click.option("--vars", "variables", help="GraphQL variables as JSON.")
@json_option
@pass_ctx
@handle_errors
def query(c: Ctx, api: str, query: str, variables: str | None, as_json: bool):
    """Run a GraphQL query or mutation against a local API.

    Sends the query to the emulator's AppSync data plane (``GraphQL`` operation).
    The emulator does not run a real GraphQL engine, so it answers with a shaped
    response; use it to test request shapes, error handling and retries, not
    real data.
    """
    c = client("appsync", c.port)
    params: dict = {"apiId": api, "query": query}
    if variables:
        params["variables"] = variables
    resp = c.graphql(**params)
    resp = {k: v for k, v in resp.items() if k != "ResponseMetadata"}
    if as_json:
        ui.print_json(dump(resp))
        return
    if isinstance(resp.get("errors"), list) and resp["errors"]:
        ui.error("GraphQL errors", json.dumps(resp["errors"], indent=2))
    else:
        ui.print_json(dump(resp.get("data", resp)))
