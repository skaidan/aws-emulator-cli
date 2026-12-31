"""Amazon API Gateway: REST, HTTP and WebSocket APIs, their routes, and calling a stage locally."""

from __future__ import annotations

import http.client
import re
import ssl
from dataclasses import dataclass, field
from typing import Any, TYPE_CHECKING
from urllib.parse import urlparse

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import AwsemuError, UsageError
from ..grants import allow_lambda, arn
from ..paths import DEFAULT_HOST, REGION
from . import COMPLETE_MAX, Service, pages

if TYPE_CHECKING:
    from ..seeding import Report

DEFAULT_STAGE = "$default"  # an HTTP API's stage without a path segment
REST_STAGE = "dev"  # where a REST API from a seed is deployed unless it says another
LAMBDA_RE = re.compile(r"function:([^/:]+)")
KINDS = {"HTTP": "HTTP", "WEBSOCKET": "WEBSOCKET"}


class ApiGatewayError(AwsemuError):
    """An API couldn't be found, or its stage couldn't be called."""


@dataclass
class Api:
    id: str
    name: str
    kind: str  # "REST" | "HTTP" | "WEBSOCKET"
    stages: list[str] = field(default_factory=list)


@dataclass
class ApiOut:
    """One API in ``awsemu api ls --json``."""

    id: str
    name: str
    kind: str  # REST, HTTP or WEBSOCKET
    stages: list[str]
    invokeUrls: list[str]  # one per stage; the URL your code uses in AWS (WebSocket: wss://)


@dataclass
class Route:
    """One route in ``awsemu api routes --json``."""

    method: str  # GET, ANY, $default, $connect…
    path: str  # "" for WebSocket routes
    integration: str  # AWS_PROXY, HTTP, MOCK…; "" when the route has none
    target: str = ""  # Lambda function name, URL; "" for MOCK


@dataclass
class InvokeOut:
    """The response in ``awsemu api invoke --json``."""

    status: int
    headers: dict[str, str]
    body: Any  # parsed JSON if the body is JSON, else text


@dataclass
class ApiResponse:
    status: int
    headers: dict[str, str]
    body: bytes
    reason: str = ""


def _v2(c: Any) -> Any:
    """The HTTP/WebSocket API client next to a REST one (same emulator), or None."""
    try:
        port = urlparse(c.meta.endpoint_url).port
        return clients.client("apigatewayv2", port) if port else None
    except Exception:
        return None


def list_rest(c: Any) -> list[Api]:
    out = []
    for a in pages(c, "get_rest_apis", "items"):
        stages = [s["stageName"] for s in c.get_stages(restApiId=a["id"]).get("item", [])]
        out.append(Api(a["id"], a.get("name", ""), "REST", stages))
    return out


def list_v2(c: Any) -> list[Api]:
    out = []
    for a in pages(c, "get_apis", "Items"):
        stages = pages(c, "get_stages", "Items", "StageName", ApiId=a["ApiId"])
        kind = KINDS.get(a.get("ProtocolType", ""), "HTTP")
        out.append(Api(a["ApiId"], a.get("Name", ""), kind, stages))
    return out


def apis(port: int) -> list[Api]:
    """Every API of the emulator: REST first, then HTTP and WebSocket."""
    return list_rest(clients.client("apigateway", port)) + list_v2(clients.client("apigatewayv2", port))


def names(c: Any) -> list[str]:
    v2 = _v2(c)
    return [a["name"] for a in pages(c, "get_rest_apis", "items")] + (
        pages(v2, "get_apis", "Items", "Name") if v2 else []
    )


def resolve(all_apis: list[Api], ref: str) -> Api:
    """An API by id, or by name when only one has it."""
    for a in all_apis:
        if a.id == ref:
            return a
    named = [a for a in all_apis if a.name == ref]
    if len(named) > 1:
        raise UsageError(
            f"{len(named)} APIs are called '{ref}'", "Use the id: " + ", ".join(f"{a.id} ({a.kind})" for a in named)
        )
    if not named:
        raise ApiGatewayError(f"no API '{ref}'", "List them with 'awsemu api ls'.")
    return named[0]


def pick_stage(api: Api, stage: str | None) -> str:
    """``stage``, or the API's only stage."""
    if stage:
        if stage not in api.stages:
            raise ApiGatewayError(
                f"{api.name} has no stage '{stage}'", "Stages: " + (", ".join(api.stages) or "none (deploy it first)")
            )
        return stage
    if len(api.stages) == 1:
        return api.stages[0]
    if not api.stages:
        raise ApiGatewayError(f"{api.name} has no stages", "Deploy it first (create_deployment, or a $default stage).")
    raise UsageError(f"{api.name} has {len(api.stages)} stages", "Say which: " + ", ".join(api.stages))


def invoke_url(api: Api, stage: str) -> str:
    """The URL your code would use in AWS (locally ``awsemu api invoke`` reaches it)."""
    scheme = "wss" if api.kind == "WEBSOCKET" else "https"
    base = f"{scheme}://{api.id}.execute-api.{REGION}.amazonaws.com"
    return base if stage == DEFAULT_STAGE else f"{base}/{stage}"


def lambda_name(uri: str) -> str:
    m = LAMBDA_RE.search(uri)
    return m.group(1) if m else uri


def _target(kind: str, uri: str) -> str:
    return "" if kind == "MOCK" else (lambda_name(uri) if kind.startswith("AWS") and "function:" in uri else uri)


def routes(c: Any, api: Api) -> list[Route]:
    """The routes of an API: REST resources and methods, or HTTP/WebSocket route keys."""
    out: list[Route] = []
    if api.kind == "REST":
        for res in pages(c, "get_resources", "items", restApiId=api.id, embed=["methods"]):
            for verb, method in sorted((res.get("resourceMethods") or {}).items()):
                if "methodIntegration" not in method:  # a listing that leaves the integration out
                    method = c.get_method(restApiId=api.id, resourceId=res["id"], httpMethod=verb)
                integ = method.get("methodIntegration") or {}
                kind = integ.get("type", "")
                out.append(Route(verb, res["path"], kind, _target(kind, integ.get("uri", ""))))
        return sorted(out, key=lambda r: (r.path, r.method))
    integrations = {i["IntegrationId"]: i for i in pages(c, "get_integrations", "Items", ApiId=api.id)}
    for r in pages(c, "get_routes", "Items", ApiId=api.id):
        verb, _, path = r["RouteKey"].partition(" ")
        integ = integrations.get(r.get("Target", "").rpartition("/")[2], {})
        kind = integ.get("IntegrationType", "")
        out.append(Route(verb, path, kind, _target(kind, integ.get("IntegrationUri", ""))))
    return sorted(out, key=lambda r: (r.path, r.method))


def routes_of(port: int, api: Api) -> list[Route]:
    service = "apigateway" if api.kind == "REST" else "apigatewayv2"
    return routes(clients.client(service, port), api)


def invoke(
    port: int,
    api_id: str,
    stage: str,
    method: str,
    path: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30,
) -> ApiResponse:
    """Call a deployed stage. The emulator routes by Host (``ID.execute-api.REGION.amazonaws.com``)
    on its own port, so connect there and send that Host; the TLS check uses the instance CA."""
    files = clients.ensure_running(port)
    if not path.startswith("/"):
        path = "/" + path
    target = path if stage == DEFAULT_STAGE else f"/{stage}{path}"
    sent = {"Host": f"{api_id}.execute-api.{REGION}.amazonaws.com", **(headers or {})}
    try:
        ctx = ssl.create_default_context(cafile=str(files.ca))
        conn = http.client.HTTPSConnection(DEFAULT_HOST, port, timeout=timeout, context=ctx)
        try:
            conn.request(method.upper(), target, body=body, headers=sent)
            resp = conn.getresponse()
            return ApiResponse(resp.status, dict(resp.getheaders()), resp.read(), resp.reason or "")
        finally:
            conn.close()
    except (OSError, http.client.HTTPException) as exc:
        raise ApiGatewayError(
            f"couldn't call {method.upper()} {target} on {api_id}: {exc}",
            "Is the emulator running ('awsemu status')? Is the API deployed to that stage?",
        ) from exc


def details(port: int, name: str) -> Any:
    api = resolve(apis(port), name)
    return {
        "Api": {"id": api.id, "name": api.name, "kind": api.kind},
        "Stages": {s: invoke_url(api, s) for s in api.stages},
        "Routes": [vars(r) for r in routes_of(port, api)],
    }


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:apigateway:REGION::/restapis/ID`` or ``/apis/ID``."""
    parts = [p for p in a.resource.split("/") if p]
    if len(parts) < 2:
        raise ApiGatewayError(f"no API id in {full}", "Use arn:aws:apigateway:REGION::/restapis/ID or /apis/ID.")
    return details(port, parts[1])


def _completions(c: Any, incomplete: str) -> list[str]:
    v2 = _v2(c)
    found = pages(c, "get_rest_apis", "items", cap=COMPLETE_MAX)
    values = [x for a in found for x in (a["id"], a.get("name", ""))]
    if v2:
        values += [x for a in pages(v2, "get_apis", "Items", cap=COMPLETE_MAX) for x in (a["ApiId"], a.get("Name", ""))]
    return [v for v in values if v]


def _function_target(v2: Any, api_id: str) -> str | None:
    """The Lambda function an HTTP API sends everything to (a lone ``$default`` route), else None."""
    keys = pages(v2, "get_routes", "Items", "RouteKey", ApiId=api_id)
    integrations = pages(v2, "get_integrations", "Items", ApiId=api_id)
    if keys != [DEFAULT_STAGE] or len(integrations) != 1:
        return None
    uri = integrations[0].get("IntegrationUri", "")
    return lambda_name(uri) if integrations[0].get("IntegrationType") == "AWS_PROXY" and "function:" in uri else None


def _by_name(c: Any, op: str, key: str, name_key: str, name: str, **kwargs: Any) -> dict[str, Any] | None:
    return next((a for a in pages(c, op, key, **kwargs) if a.get(name_key) == name), None)


def _apply_function(v2: Any, lam: Any, name: str, function: str) -> tuple[str, str]:
    """An HTTP API whose every route goes to ``function`` (quick create); the emulator needs the permission."""
    target = allow_lambda(
        lam, function, "apigateway.amazonaws.com", arn("execute-api", "*/*/*"), f"awsemu-apigw-{name}"
    )
    found = _by_name(v2, "get_apis", "Items", "Name", name)
    if not found or found.get("ProtocolType") != "HTTP":
        v2.create_api(Name=name, ProtocolType="HTTP", Target=target)
        return "created", f"HTTP -> {function}"
    if _function_target(v2, found["ApiId"]) == function:
        return "unchanged", ""
    v2.update_api(ApiId=found["ApiId"], Target=target)
    return "updated", f"-> {function}"


def _apply_openapi(rest: Any, v2: Any, api: dict[str, Any], base_dir: Any) -> tuple[str, str]:
    """An imported definition: REST is deployed to a stage, HTTP gets the ``$default`` stage with auto-deploy."""
    name, body = api["name"], seedlib.read_openapi(api, base_dir)
    if api.get("type") == "rest":
        stage = api.get("stage", REST_STAGE)
        found = _by_name(rest, "get_rest_apis", "items", "name", name)
        if found:
            rest.put_rest_api(restApiId=found["id"], mode="overwrite", body=body.encode())
        api_id = found["id"] if found else rest.import_rest_api(body=body.encode())["id"]
        rest.create_deployment(restApiId=api_id, stageName=stage)
        return ("updated" if found else "created"), f"REST, stage {stage}"
    found = _by_name(v2, "get_apis", "Items", "Name", name)
    if found:
        v2.reimport_api(ApiId=found["ApiId"], Body=body)
    api_id = found["ApiId"] if found else v2.import_api(Body=body)["ApiId"]
    if DEFAULT_STAGE not in pages(v2, "get_stages", "Items", "StageName", ApiId=api_id):
        v2.create_stage(ApiId=api_id, StageName=DEFAULT_STAGE, AutoDeploy=True)
    return ("updated" if found else "created"), "HTTP"


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    rest, v2, lam = (clients.client(s, port) for s in ("apigateway", "apigatewayv2", "lambda"))
    for api in seed.section("apis"):
        name = api["name"]
        try:
            if "function" in api:
                result, detail = _apply_function(v2, lam, name, api["function"])
            else:
                result, detail = _apply_openapi(rest, v2, api, seed.base_dir)
            report.add("api", name, result, detail)
        except Exception as exc:
            report.add("api", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    """HTTP APIs that send everything to one function; the rest are left out with a note."""
    v2 = clients.client("apigatewayv2", port)
    out = []
    for a in pages(v2, "get_apis", "Items"):
        function = _function_target(v2, a["ApiId"]) if a.get("ProtocolType") == "HTTP" else None
        if function and opts.objects_dir is None:  # its function isn't exported either: the seed couldn't apply
            opts.notes.append(f"skipped API {a['Name']} (its function {function} needs --objects-dir to be exported)")
        elif function:
            out.append({"name": a["Name"], "function": function})
        else:
            opts.notes.append(f"skipped API {a['Name']} (export its definition with `aws apigateway get-export`)")
    for a in pages(clients.client("apigateway", port), "get_rest_apis", "items"):
        opts.notes.append(f"skipped API {a['name']} (export its definition with `aws apigateway get-export`)")
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Import API definitions from a real AWS account (read-only, skips sensitive data)."""
    return []


SERVICE = Service(
    name="apigateway",
    label="APIs",
    names=names,
    details=details,
    describe=describe,
    completions={"api": _completions},
    seed_section="apis",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={
        "watch": "APIs change when someone deploys; seeds cover them",
        "cost": "API Gateway requests aren't priced yet",
    },
)
