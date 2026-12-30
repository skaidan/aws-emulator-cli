"""``awsemu sts``: STS caller identity and role assumption (v0.17)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import sts as svc


@click.group()
def sts():
    """STS: caller identity and role assumption."""


@sts.command(name="whoami")
@json_option
@pass_ctx
@handle_errors
def whoami(c: Ctx, as_json: bool):
    """Print the caller identity (GetCallerIdentity)."""
    found = svc.details(c.port, "caller")
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Account", "UserId", "Arn"],
        [[found.get("Account", ""), found.get("UserId", ""), found.get("Arn", "")]],
    )


@sts.command(name="assume")
@click.argument("role_arn")
@click.option("--session", default="awsemu", help="Session name.")
@click.option("--duration", type=int, default=3600, help="Session duration in seconds.")
@json_option
@pass_ctx
@handle_errors
def assume(c: Ctx, role_arn: str, session: str, duration: int, as_json: bool):
    """Assume a role and print temporary credentials.

    The emulator doesn't enforce IAM, so this proves the call shape works but
    not that a real AWS account would allow it.
    """
    c = client("sts", c.port)
    resp = c.assume_role(
        RoleArn=role_arn,
        RoleSessionName=session,
        DurationSeconds=duration,
    )
    creds = resp.get("Credentials", {})
    out = {
        "AccessKeyId": creds.get("AccessKeyId"),
        "SecretAccessKey": creds.get("SecretAccessKey"),
        "SessionToken": creds.get("SessionToken"),
        "Expiration": str(creds.get("Expiration", "")),
    }
    if as_json:
        ui.print_json(dump(out))
        return
    ui.table(["Key", "Value"], [[k, v] for k, v in out.items() if v])
