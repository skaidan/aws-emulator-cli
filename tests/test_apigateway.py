"""``awsemu api`` and the API Gateway service, with fake clients and a fake HTTPS connection."""

import json

import click
import pytest

from awsemu import clients, errors
from awsemu.cli import cli
from awsemu.commands.apigw import split_args
from awsemu.services import apigateway as svc
from awsemu.services.apigateway import Api
from tests.conftest import aws_error
from tests.test_services import FakeClient

LAMBDA_URI = (
    "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/"
    "arn:aws:lambda:us-east-1:000000000000:function:orders:live/invocations"
)


def rest(**extra):
    return FakeClient(
        get_rest_apis=[{"items": [{"id": "r1", "name": "shop"}]}],
        get_stages={"item": [{"stageName": "dev"}, {"stageName": "prod"}]},
        get_resources=[
            {
                "items": [
                    {"id": "root", "path": "/"},
                    {
                        "id": "a",
                        "path": "/orders",
                        "resourceMethods": {
                            "POST": {"methodIntegration": {"type": "AWS_PROXY", "uri": LAMBDA_URI}},
                            "GET": {"methodIntegration": {"type": "MOCK"}},
                        },
                    },
                    {"id": "b", "path": "/proxy", "resourceMethods": {"ANY": {}}},
                ]
            }
        ],
        get_method={"methodIntegration": {"type": "HTTP", "uri": "http://example.com/x"}},
        **extra,
    )


def v2():
    return FakeClient(
        get_apis=[{"Items": [{"ApiId": "h1", "Name": "web", "ProtocolType": "HTTP"}]}],
        get_stages=[{"Items": [{"StageName": "$default"}]}],
        get_routes=[
            {
                "Items": [
                    {"RouteKey": "GET /hi", "Target": "integrations/i1"},
                    {"RouteKey": "$default", "Target": "integrations/i2"},
                ]
            }
        ],
        get_integrations=[
            {
                "Items": [
                    {
                        "IntegrationId": "i1",
                        "IntegrationType": "AWS_PROXY",
                        "IntegrationUri": "arn:aws:lambda:us-east-1:0:function:hi",
                    },
                    {"IntegrationId": "i2", "IntegrationType": "HTTP_PROXY", "IntegrationUri": "http://up.example"},
                ]
            }
        ],
    )


@pytest.fixture
def fakes(monkeypatch, running):
    made = {"apigateway": rest(), "apigatewayv2": v2()}
    monkeypatch.setattr(clients, "client", lambda service, port, **kw: made[service])
    return made


def test_ls_mixes_rest_and_http(runner, fakes):
    out = runner.invoke(cli, ["api", "ls"]).output
    assert "shop" in out and "web" in out and "REST" in out and "HTTP" in out
    data = json.loads(runner.invoke(cli, ["api", "ls", "--json"]).output)
    assert data[0] == {
        "id": "r1",
        "name": "shop",
        "kind": "REST",
        "stages": ["dev", "prod"],
        "invokeUrls": [
            "https://r1.execute-api.us-east-1.amazonaws.com/dev",
            "https://r1.execute-api.us-east-1.amazonaws.com/prod",
        ],
    }
    assert data[1]["invokeUrls"] == ["https://h1.execute-api.us-east-1.amazonaws.com"]  # $default: no segment


def test_routes_rest_integrations(runner, fakes):
    data = json.loads(runner.invoke(cli, ["api", "routes", "shop", "--json"]).output)
    assert data == [
        {"method": "GET", "path": "/orders", "integration": "MOCK", "target": ""},
        {"method": "POST", "path": "/orders", "integration": "AWS_PROXY", "target": "orders"},
        {"method": "ANY", "path": "/proxy", "integration": "HTTP", "target": "http://example.com/x"},
    ]
    assert "AWS_PROXY → orders" in runner.invoke(cli, ["api", "routes", "r1"]).output


def test_routes_v2(runner, fakes):
    data = json.loads(runner.invoke(cli, ["api", "routes", "web", "--json"]).output)
    assert data == [
        {"method": "$default", "path": "", "integration": "HTTP_PROXY", "target": "http://up.example"},
        {"method": "GET", "path": "/hi", "integration": "AWS_PROXY", "target": "hi"},
    ]


def test_unknown_and_ambiguous_names(runner, fakes):
    result = runner.invoke(cli, ["api", "routes", "nope"])
    assert result.exit_code == 1 and "no API 'nope'" in result.output
    with pytest.raises(errors.UsageError, match="2 APIs"):
        svc.resolve([Api("a", "x", "REST"), Api("b", "x", "HTTP")], "x")
    assert svc.resolve([Api("a", "x", "REST"), Api("b", "y", "HTTP")], "b").name == "y"


def test_stage_defaulting():
    assert svc.pick_stage(Api("a", "x", "REST", ["dev"]), None) == "dev"
    with pytest.raises(errors.UsageError) as exc:
        svc.pick_stage(Api("a", "x", "REST", ["dev", "prod"]), None)
    assert "dev, prod" in exc.value.hint
    with pytest.raises(errors.AwsemuError, match="no stages"):
        svc.pick_stage(Api("a", "x", "REST"), None)
    with pytest.raises(errors.AwsemuError) as exc:
        svc.pick_stage(Api("a", "x", "REST", ["dev"]), "qa")
    assert "Stages: dev" in exc.value.hint
    assert svc.pick_stage(Api("a", "x", "HTTP", ["$default"]), "$default") == "$default"


def test_invoke_url():
    assert svc.invoke_url(Api("h", "w", "HTTP"), "$default") == "https://h.execute-api.us-east-1.amazonaws.com"
    assert svc.invoke_url(Api("h", "w", "HTTP"), "v1") == "https://h.execute-api.us-east-1.amazonaws.com/v1"
    assert svc.invoke_url(Api("w", "w", "WEBSOCKET"), "p").startswith("wss://w.execute-api")


def test_split_args():
    assert split_args(("shop", "get", "/a")) == ("shop", None, "GET", "/a")
    assert split_args(("shop", "prod", "POST", "/a")) == ("shop", "prod", "POST", "/a")
    with pytest.raises(click.UsageError, match="not an HTTP method"):
        split_args(("shop", "FETCH", "/a"))
    with pytest.raises(click.UsageError, match="not an HTTP method"):
        split_args(("shop", "prod", "/a", "GET"))  # METHOD and PATH swapped
    with pytest.raises(click.UsageError):
        split_args(("shop", "GET"))


class FakeConn:
    last = None
    status = 200

    def __init__(self, host, port, timeout=None, context=None):
        FakeConn.last = {"host": host, "port": port, "timeout": timeout}

    def request(self, method, url, body=None, headers=None):
        FakeConn.last.update(method=method, url=url, body=body, headers=headers)

    def getresponse(self):
        class R:
            status = FakeConn.status
            reason = "OK"

            def getheaders(self):
                return [("content-type", "application/json")]

            def read(self):
                return b'{"hi": "there"}'

        return R()

    def close(self):
        pass


def patch_https(monkeypatch, conn=FakeConn):
    monkeypatch.setattr(svc.http.client, "HTTPSConnection", conn)
    monkeypatch.setattr(svc.ssl, "create_default_context", lambda **kw: None)  # the fake CA isn't a certificate
    FakeConn.status = 200


def test_invoke_sends_the_api_host_and_stage_path(monkeypatch, running):
    patch_https(monkeypatch)
    resp = svc.invoke(9297, "r1", "dev", "get", "hello?x=1", b"b", {"x-k": "v"})
    assert FakeConn.last["host"] == "127.0.0.1" and FakeConn.last["port"] == 9297
    assert FakeConn.last["method"] == "GET" and FakeConn.last["url"] == "/dev/hello?x=1"
    assert FakeConn.last["headers"] == {"Host": "r1.execute-api.us-east-1.amazonaws.com", "x-k": "v"}
    assert (resp.status, resp.body) == (200, b'{"hi": "there"}')
    svc.invoke(9297, "h1", "$default", "GET", "/hi")
    assert FakeConn.last["url"] == "/hi"


def test_invoke_connection_errors_have_a_hint(monkeypatch, running):
    class Refused(FakeConn):
        def request(self, *a, **k):
            raise ConnectionRefusedError("refused")

    patch_https(monkeypatch, Refused)
    with pytest.raises(svc.ApiGatewayError) as exc:
        svc.invoke(9297, "r1", "dev", "GET", "/x")
    assert "refused" in str(exc.value) and exc.value.hint


def test_invoke_command(runner, fakes, monkeypatch):
    patch_https(monkeypatch)
    result = runner.invoke(cli, ["api", "invoke", "shop", "dev", "post", "/orders", "-d", '{"a": 1}', "-H", "x-k: v"])
    assert result.exit_code == 0, result.output
    assert "HTTP 200" in result.output and '"hi"' in result.output
    assert FakeConn.last["url"] == "/dev/orders" and FakeConn.last["body"] == b'{"a": 1}'
    assert FakeConn.last["headers"]["x-k"] == "v"
    # two stages and none given: asks which
    result = runner.invoke(cli, ["api", "invoke", "shop", "GET", "/orders"])
    assert result.exit_code == 2 and "dev, prod" in result.output
    # the HTTP API has one stage
    assert runner.invoke(cli, ["api", "invoke", "web", "GET", "/hi"]).exit_code == 0
    assert FakeConn.last["url"] == "/hi"
    FakeConn.status = 404
    result = runner.invoke(cli, ["api", "invoke", "web", "GET", "/hi", "--json"])
    assert result.exit_code == 1 and json.loads(result.output)["status"] == 404
    assert runner.invoke(cli, ["api", "invoke", "web", "FETCH", "/hi"]).exit_code == 2


def test_data_from_a_file_and_bad_header(runner, fakes, monkeypatch, tmp_path):
    patch_https(monkeypatch)
    f = tmp_path / "b.json"
    f.write_text("{}")
    runner.invoke(cli, ["api", "invoke", "web", "PUT", "/x", "-d", f"@{f}"])
    assert FakeConn.last["body"] == b"{}"
    assert runner.invoke(cli, ["api", "invoke", "web", "GET", "/x", "-H", "nocolon"]).exit_code == 2
    assert runner.invoke(cli, ["api", "invoke", "web", "GET", "/x", "-d", "@/no/such"]).exit_code == 2


def test_registry_hooks(fakes):
    assert svc.names(fakes["apigateway"]) == ["shop"]
    assert list(svc.SERVICE.completions["api"](fakes["apigateway"], "")) == ["r1", "shop"]
    from awsemu.arns import parse_arn

    with pytest.raises(errors.AwsemuError):
        svc.describe(parse_arn("arn:aws:apigateway:us-east-1::/restapis"), 9297, "x")


# --------------------------------------------------------------------------- seeds


def seed_of(text, tmp_path):
    from awsemu import seed

    (tmp_path / "api.yaml").write_text("openapi: 3.0.1\ninfo: {title: whatever}\npaths: {}\n")
    return seed.load_text(text, "seed.yaml", tmp_path)


def apply_seed(monkeypatch, seed, **clients_by_service):
    from awsemu.seeding import Report

    fakes = {"apigateway": FakeClient(), "apigatewayv2": FakeClient(), "lambda": FakeClient(), **clients_by_service}
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: fakes[service])
    report = Report()
    svc.apply(seed, 9297, report)
    return report.rows, fakes


FN = {"Configuration": {"FunctionArn": "arn:aws:lambda:us-east-1:000000000000:function:orders-handler"}}


def quick(uri):
    return FakeClient(
        get_apis=[{"Items": [{"ApiId": "h1", "Name": "orders", "ProtocolType": "HTTP"}]}],
        get_routes=[{"Items": [{"RouteKey": "$default"}]}],
        get_integrations=[{"Items": [{"IntegrationType": "AWS_PROXY", "IntegrationUri": uri}]}],
    )


def test_apply_function_creates_a_quick_api_and_the_permission(monkeypatch, tmp_path):
    seed = seed_of("apis:\n  - {name: orders, function: orders-handler}\n", tmp_path)
    lam = FakeClient(get_function=FN)
    v2 = FakeClient(get_apis=[{"Items": []}])
    rows, _ = apply_seed(monkeypatch, seed, **{"lambda": lam, "apigatewayv2": v2})
    assert rows == [["api", "orders", "created", "HTTP -> orders-handler"]]
    assert v2.calls == [
        ("create_api", {"Name": "orders", "ProtocolType": "HTTP", "Target": FN["Configuration"]["FunctionArn"]})
    ]
    permission = dict(lam.calls)["add_permission"]
    assert permission["Principal"] == "apigateway.amazonaws.com" and permission["StatementId"] == "awsemu-apigw-orders"


def test_apply_function_unchanged_updated_and_permission_conflict(monkeypatch, tmp_path):
    seed = seed_of("apis:\n  - {name: orders, function: orders-handler}\n", tmp_path)
    lam = FakeClient(
        get_function=FN, add_permission=lambda **kw: (_ for _ in ()).throw(aws_error("ResourceConflictException"))
    )
    v2 = quick("arn:aws:lambda:us-east-1:000000000000:function:orders-handler")
    rows, _ = apply_seed(monkeypatch, seed, **{"lambda": lam, "apigatewayv2": v2})
    assert rows == [["api", "orders", "unchanged", ""]]  # the permission was already there
    assert not [c for c in v2.calls if c[0] in ("create_api", "update_api")]

    v2 = quick("arn:aws:lambda:us-east-1:000000000000:function:old")
    rows, _ = apply_seed(monkeypatch, seed, **{"lambda": FakeClient(get_function=FN), "apigatewayv2": v2})
    assert rows == [["api", "orders", "updated", "-> orders-handler"]]
    assert v2.calls[-1] == ("update_api", {"ApiId": "h1", "Target": FN["Configuration"]["FunctionArn"]})


def test_apply_function_failure_is_reported_not_raised(monkeypatch, tmp_path):
    seed = seed_of("apis:\n  - {name: orders, function: nope}\n", tmp_path)
    rows, _ = apply_seed(monkeypatch, seed)  # the fake Lambda has no such function: get_function returns {}
    assert rows[0][:3] == ["api", "orders", "failed"]


def test_apply_rest_openapi_imports_then_deploys_and_overwrites(monkeypatch, tmp_path):
    seed = seed_of("apis:\n  - {name: legacy, openapi: api.yaml, type: rest, stage: prod}\n", tmp_path)
    rest = FakeClient(get_rest_apis=[{"items": []}], import_rest_api={"id": "r1"})
    rows, _ = apply_seed(monkeypatch, seed, apigateway=rest)
    assert rows == [["api", "legacy", "created", "REST, stage prod"]]
    ops = dict(rest.calls)
    assert json.loads(ops["import_rest_api"]["body"])["info"]["title"] == "legacy"  # named as the seed says
    assert ops["create_deployment"] == {"restApiId": "r1", "stageName": "prod"}

    rest = FakeClient(get_rest_apis=[{"items": [{"id": "r9", "name": "legacy"}]}])
    rows, _ = apply_seed(monkeypatch, seed, apigateway=rest)
    assert rows[0][2] == "updated"
    assert [c[0] for c in rest.calls] == ["put_rest_api", "create_deployment"]
    assert rest.calls[0][1]["mode"] == "overwrite" and rest.calls[1][1]["restApiId"] == "r9"


def test_apply_http_openapi_imports_and_ensures_the_default_stage(monkeypatch, tmp_path):
    seed = seed_of("apis:\n  - {name: legacy, openapi: api.yaml}\n", tmp_path)
    v2 = FakeClient(get_apis=[{"Items": []}], import_api={"ApiId": "h1"}, get_stages=[{"Items": []}])
    rows, _ = apply_seed(monkeypatch, seed, apigatewayv2=v2)
    assert rows == [["api", "legacy", "created", "HTTP"]]
    assert v2.calls[-1] == ("create_stage", {"ApiId": "h1", "StageName": "$default", "AutoDeploy": True})

    v2 = FakeClient(
        get_apis=[{"Items": [{"ApiId": "h2", "Name": "legacy"}]}], get_stages=[{"Items": [{"StageName": "$default"}]}]
    )
    rows, _ = apply_seed(monkeypatch, seed, apigatewayv2=v2)
    assert rows[0][2] == "updated"
    assert [c[0] for c in v2.calls] == ["reimport_api"]  # the stage is there: not created again


def test_export_keeps_quick_apis_and_notes_the_rest(monkeypatch, tmp_path):
    from awsemu import seed

    v2 = FakeClient(
        get_apis=[
            {
                "Items": [
                    {"ApiId": "h1", "Name": "orders", "ProtocolType": "HTTP"},
                    {"ApiId": "h2", "Name": "chat", "ProtocolType": "WEBSOCKET"},
                ]
            }
        ],
        get_routes=[{"Items": [{"RouteKey": "$default"}]}],
        get_integrations=[
            {"Items": [{"IntegrationType": "AWS_PROXY", "IntegrationUri": LAMBDA_URI.split("/functions/")[1][:-12]}]}
        ],
    )
    rest = FakeClient(get_rest_apis=[{"items": [{"id": "r1", "name": "shop"}]}])
    monkeypatch.setattr(
        "awsemu.clients.client", lambda service, port: {"apigatewayv2": v2, "apigateway": rest}[service]
    )
    opts = seed.ExportOptions(tmp_path / "objects", tmp_path, False)
    assert svc.export(9297, opts) == [{"name": "orders", "function": "orders"}]
    assert [n.split(" (")[0] for n in opts.notes] == ["skipped API chat", "skipped API shop"]
    # Without --objects-dir the function isn't exported, so neither is the API that needs it.
    opts = seed.ExportOptions(None, tmp_path, False)
    assert svc.export(9297, opts) == []
    assert "skipped API orders (its function orders needs --objects-dir" in opts.notes[0]
