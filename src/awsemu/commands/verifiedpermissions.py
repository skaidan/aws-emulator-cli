"""``awsemu avp``: Verified Permissions policy stores (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import verifiedpermissions as svc


@click.group()
def avp():
    """Verified Permissions: Cedar policy stores."""


@avp.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List Verified Permissions policy stores."""
    found = svc.names(client("verifiedpermissions", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Policy Store"],
        [[n] for n in found],
        empty="No Verified Permissions policy stores.",
    )


@avp.command(name="check")
@click.argument("policy_store")
@click.argument("principal")
@click.argument("action")
@click.argument("resource")
@json_option
@pass_ctx
@handle_errors
def check(c: Ctx, policy_store: str, principal: str, action: str, resource: str, as_json: bool):
    """Check a Cedar policy: principal, action, resource against a policy store."""
    c = client("verifiedpermissions", c.port)
    try:
        resp = c.is_authorized(
            policyStoreId=policy_store,
            principal=principal,
            action=action,
            resource=resource,
        )
    except Exception as exc:
        raise RuntimeErrorWithHint(str(exc), "Check the policy store exists: awsemu avp ls")
    result = resp.get("decision", "UNKNOWN")
    if as_json:
        ui.print_json(dump({"decision": result, "policyStore": policy_store}))
        return
    ui.table(["Decision"], [[result]])
