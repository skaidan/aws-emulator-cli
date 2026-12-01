"""``awsemu api``: API Gateway APIs, their routes, and calling a stage locally."""

from __future__ import annotations

import json
from pathlib import Path

import click

from .. import exitcodes, ui
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import apigateway as svc
from ..services.apigateway import ApiOut, InvokeOut, Route

VERBS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "ANY")


@click.group()
def api():
    """API Gateway: REST, HTTP and WebSocket APIs."""


@api.command(name="ls")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List APIs with their stages and invoke URLs."""
    found = [ApiOut(a.id, a.name, a.kind, a.stages, [svc.invoke_url(a, s) for s in a.stages]) for a in svc.apis(c.port)]
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["api", "id", "kind", "stages", "invoke URL"],
        [[a.name, a.id, a.kind, ", ".join(a.stages), "\n".join(a.invokeUrls)] for a in found],
        empty="No APIs.",
    )


@api.command(name="routes")
@click.argument("api_ref", metavar="API", shell_complete=complete("api"))
@json_option
@pass_ctx
@handle_errors
def routes_cmd(c: Ctx, api_ref: str, as_json: bool):
    """List an API's routes and what each one calls (API is its id or name)."""
    found = svc.routes_of(c.port, svc.resolve(svc.apis(c.port), api_ref))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["method", "path", "integration"],
        [[r.method, r.path, _integration(r)] for r in found],
        empty="No routes.",
    )


def _integration(r: Route) -> str:
    return f"{r.integration} → {r.target}" if r.target else r.integration


def split_args(args: tuple[str, ...]) -> tuple[str, str | None, str, str]:
    """``API METHOD PATH`` or ``API STAGE METHOD PATH`` -> (api, stage or None, METHOD, path)."""
    if len(args) == 3:
        ref, method, path = args
        stage = None
    elif len(args) == 4:
        ref, stage, method, path = args
    else:
        raise click.UsageError("expected API [STAGE] METHOD PATH")
    if method.upper() not in VERBS:
        raise click.UsageError(f"'{method}' is not an HTTP method ({', '.join(VERBS)})")
    return ref, stage, method.upper(), path


def _body(data: str | None) -> bytes | None:
    if data is None:
        return None
    if data.startswith("@"):
        try:
            return Path(data[1:]).read_bytes()
        except OSError as exc:
            raise click.BadParameter(f"can't read {data[1:]}: {exc.strerror}", param_hint="--data") from exc
    return data.encode()


def _headers(values: tuple[str, ...]) -> dict[str, str]:
    out = {}
    for v in values:
        k, sep, val = v.partition(":")
        if not sep or not k.strip():
            raise click.BadParameter(f"'{v}' is not 'Name: value'", param_hint="--header")
        out[k.strip()] = val.strip()
    return out


@api.command(name="invoke")
@click.argument("args", nargs=-1, metavar="API [STAGE] METHOD PATH")
@click.option("-d", "--data", metavar="TEXT|@FILE", help="Request body: text, or @file to read it from a file.")
@click.option("-H", "--header", "header", multiple=True, metavar="'NAME: VALUE'", help="A request header (repeatable).")
@json_option
@pass_ctx
@handle_errors
def invoke_cmd(c: Ctx, args: tuple[str, ...], data: str | None, header: tuple[str, ...], as_json: bool):
    """Call a deployed API stage locally.

    The emulator routes by Host, so awsemu connects to it and sends the host your
    code would use in AWS (API.execute-api.REGION.amazonaws.com). API is an id or a
    name; STAGE can be left out when the API has one. Exits 1 on an HTTP error (>= 400).

    \b
      awsemu api invoke shop GET /items
      awsemu api invoke shop prod POST /items -d '{"name": "pen"}' -H 'x-key: 1'
    """
    ref, stage, method, path = split_args(args)
    body, headers = _body(data), _headers(header)
    found = svc.resolve(svc.apis(c.port), ref)
    resp = svc.invoke(c.port, found.id, svc.pick_stage(found, stage), method, path, body, headers)
    text = resp.body.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
        is_json = True
    except ValueError:
        parsed, is_json = text, False
    if as_json:
        ui.print_json(dump(InvokeOut(resp.status, resp.headers, parsed)))
    else:
        ui.echo(f"HTTP {resp.status} {resp.reason}".strip(), "muted")
        if is_json:
            ui.print_json(parsed)
        elif text:
            click.echo(text)
    if resp.status >= 400:
        raise SystemExit(exitcodes.FAILED)
