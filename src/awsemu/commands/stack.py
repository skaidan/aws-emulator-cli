"""``awsemu stack``: CloudFormation stacks (seeds are more reliable; see docs/seeds.md)."""

from __future__ import annotations

import sys
from pathlib import Path

import click

from .. import exitcodes, ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx, yes_option
from ..jsontypes import dump
from ..services import cloudformation as svc
from ._common import parse_kv


@click.group()
def stack():
    """CloudFormation stacks: deploy a template, follow its events, read its outputs.

    The emulator's CloudFormation is the least complete part of it: a stack can say CREATE_COMPLETE without creating
    a resource. 'deploy' looks for each resource in its service and says what is missing. Seeds are more reliable.
    """


def _short(text: str) -> str:
    return text if len(text) <= 60 else text[:59] + "…"  # a wait condition's id is a long signed URL


def _show(ev: svc.EventOut, as_json: bool) -> None:
    if as_json:
        click.echo(ui.to_json(dump(ev), indent=None))
        return
    ui.echo(f"{ev.time[11:19]}  {ev.status:<28} {ev.resource}  {ev.type}  {ev.reason or ''}".rstrip())


@stack.command()
@click.argument("template", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--name", help="Stack name (default: the template's file name without its extension).")
@click.option("--param", "params", multiple=True, metavar="KEY=VALUE", help="A template parameter; repeat for more.")
@json_option
@pass_ctx
@handle_errors
def deploy(c: Ctx, template: Path, name: str | None, params: tuple[str, ...], as_json: bool):
    """Create or update a stack from a template (YAML or JSON), then check what it really created.

    Prints the events as they happen. Exits 1 if the stack fails or a resource it lists isn't in its service.
    Parameters you don't give go back to the template's defaults.
    """
    name = name or template.stem
    parameters = parse_kv(params, "--param")
    result = svc.deploy(
        c.port,
        name,
        template.read_text(encoding="utf-8"),
        parameters,
        on_event=None if as_json else lambda ev: _show(ev, False),
        on_note=lambda text: ui.echo(text, "muted", err=True),
    )
    if as_json:
        ui.print_json(dump(result))
    else:
        if not result.changed:
            ui.echo(f"No changes: {name} already matches {template}.", "muted")
        if result.status in svc.SUCCESS:
            ui.success(f"{name}: {result.status}")
        else:
            ui.error(f"{name}: {result.status}", result.reason)
        ui.table(
            ["resource", "type", "physical id", "in its service", "note"],
            [[r.logical, r.type, _short(r.physical), r.state, r.note] for r in result.resources],
            empty="No resources checked.",
        )
        gaps = [r.logical for r in result.resources if r.state == "known gap"]
        if result.missing:
            gone = ", ".join(r.logical for r in result.resources if r.state == "missing")
            ui.warn(
                f"{name} says {result.status} but {result.missing} resource(s) don't exist: {gone}. "
                "Seeds are more reliable: see docs/seeds.md"
            )
        if gaps:
            ui.warn(f"{', '.join(gaps)}: {svc.GAP}.")
    if not result.ok:
        sys.exit(exitcodes.FAILED)


@stack.command(name="ls")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List the stacks (deleted ones aren't shown)."""
    found = svc.stacks(client("cloudformation", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["stack", "status", "created"],
        [[s.name, s.status, s.created[:19].replace("T", " ")] for s in found],
        empty="No stacks. Deploy one with: awsemu stack deploy TEMPLATE",
    )


@stack.command()
@click.argument("name", shell_complete=complete("stack"))
@click.option("--follow", "-f", is_flag=True, help="Keep waiting until the operation in progress ends.")
@json_option
@pass_ctx
@handle_errors
def events(c: Ctx, name: str, follow: bool, as_json: bool):
    """Print a stack's events, oldest first; --json prints one object per line."""
    cf = client("cloudformation", c.port)
    try:
        for ev in svc.follow(cf, name) if follow else svc.events(cf, name):
            _show(ev, as_json)
    except KeyboardInterrupt:
        pass


@stack.command()
@click.argument("name", shell_complete=complete("stack"))
@json_option
@pass_ctx
@handle_errors
def outputs(c: Ctx, name: str, as_json: bool):
    """Print a stack's outputs."""
    found = svc.outputs(client("cloudformation", c.port), name)
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(["key", "value", "description"], [[o.key, o.value, o.description] for o in found], empty="No outputs.")


@stack.command()
@click.argument("name", shell_complete=complete("stack"))
@yes_option
@pass_ctx
@handle_errors
def rm(c: Ctx, name: str, yes: bool):
    """Delete a stack and the resources it made."""
    cf = client("cloudformation", c.port)
    if not yes:
        click.confirm(f"Delete stack {name} and its resources?", abort=True)
    svc.delete(cf, name)
    ui.success(f"deleted {name}")
