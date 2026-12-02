"""``awsemu appconfig``: AppConfig applications, and the configuration an app would receive."""

from __future__ import annotations

import json

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import appconfig as svc


@click.group()
def appconfig():
    """AppConfig: applications, environments and profiles, and what the app would read."""


@appconfig.command(name="ls")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List applications with their environments and profiles."""
    found = svc.apps(client("appconfig", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["application", "environments", "profiles"],
        [[a.name, ", ".join(a.environments), ", ".join(a.profiles)] for a in found],
        empty="No AppConfig applications. Add some under 'appconfig:' in a seed.",
    )


@appconfig.command(name="get")
@click.argument("app", shell_complete=complete("appconfig-app"))
@click.argument("env")
@click.argument("profile")
@json_option
@pass_ctx
@handle_errors
def get(c: Ctx, app: str, env: str, profile: str, as_json: bool):
    """Print the configuration the app would receive for APP, ENV and PROFILE.

    It's read through the data plane (what the AppConfig agent or SDK reads), so only a deployed version
    shows: a seed deploys the hosted profiles it lists. JSON content is printed formatted.
    """
    found = svc.read(client("appconfigdata", c.port), app, env, profile)
    if as_json:
        ui.print_json(dump(found))
    elif isinstance(found.content, str):
        click.echo(found.content)
    else:
        click.echo(json.dumps(found.content, indent=2))
