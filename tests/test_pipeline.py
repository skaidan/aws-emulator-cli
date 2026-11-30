"""The proxy pipeline's steps and observers, with no sockets."""

import http.client
import json
from types import SimpleNamespace

import pytest
from botocore.exceptions import ClientError

from tests.test_proxy import aws, client, ops, proxy  # noqa: F401  (fixtures)

from awsemu import faults, pipeline


class Stub:
    """Just enough of a ProxyServer."""

    emulator_port = 4566

    def __init__(self, rules=(), forward=None, shadow=False):
        self.faults = faults.FaultSet(list(rules))
        self.steps = [pipeline.identify, pipeline.inject_faults, pipeline.forward]
        self.observers = [pipeline.record, pipeline.shadow]
        self.events = []
        self.records = []
        self.offers = []
        self._forward = forward or (lambda *a: (200, [("x-amzn-RequestId", "r1")], b"ok"))
        self.shadow = SimpleNamespace(offer=lambda *a: self.offers.append(a)) if shadow else None

    def forward(self, *args):
        self.events.append("forward")
        return self._forward(*args)

    def record(self, *args):
        self.events.append("record")
        self.records.append(args)
        return {"id": len(self.records)}


def make(**kw):
    headers = [
        ("Host", "x"),
        ("X-Amz-Target", "DynamoDB_20120810.ListTables"),
        ("Content-Type", "application/x-amz-json-1.0"),
    ]
    return pipeline.Exchange("POST", "/", headers, b"{}", 1.0, **kw)


def rule(spec):
    return faults.parse(spec)


def test_success_records_then_offers_to_shadow():
    server = Stub(shadow=True)
    ex = make()
    pipeline.run(server, ex)
    assert (ex.status, ex.resp_body, ex.request_id) == (200, b"ok", "r1")
    assert ex.call == {"id": 1}
    assert server.events == ["forward", "record"]
    assert server.offers[0][0] == {"id": 1}
    assert server.records[0][5] is None  # no error code


def test_terminal_step_stops_steps_but_not_observers():
    server = Stub(rules=[rule("dynamodb=500")])
    ex = make()
    pipeline.run(server, ex)
    assert ex.status == 500
    assert server.events == ["record"]  # forward never ran, record did


def test_synthetic_error_is_recorded_and_not_offered_to_shadow():
    server = Stub(rules=[rule("dynamodb=throttle")], shadow=True)
    ex = make()
    pipeline.run(server, ex)
    assert ex.error == "ThrottlingException"
    assert json.loads(ex.resp_body)["__type"] == "ThrottlingException"
    assert ex.request_id and server.records[0][4] == ex.status
    assert server.offers == []


def test_reset_is_recorded_with_status_zero():
    server = Stub(rules=[rule("dynamodb=reset")], shadow=True)
    ex = make()
    pipeline.run(server, ex)
    assert ex.reset and ex.done
    args = server.records[0]
    assert (args[4], args[5], args[11]) == (0, "ConnectionReset", (b"{}", [], b""))
    assert server.events == ["record"] and server.offers == []


def test_latency_sleeps_and_keeps_started(monkeypatch):
    slept = []
    monkeypatch.setattr(pipeline.time, "sleep", slept.append)
    server = Stub(rules=[rule("dynamodb=latency:250ms")], shadow=True)
    ex = make()
    pipeline.run(server, ex)
    assert slept == [0.25]
    assert ex.started == 1.0 and ex.status == 200
    assert ex.label and len(server.offers) == 1  # delayed, but still the emulator's answer


@pytest.mark.parametrize("exc", [OSError("boom"), http.client.HTTPException("bad")])
def test_unreachable_emulator_is_a_502(exc):
    def fail(*a):
        raise exc

    server = Stub(forward=fail, shadow=True)
    ex = make()
    pipeline.run(server, ex)
    assert (ex.status, ex.error) == (502, "EmulatorUnreachable")
    assert b"4566" in ex.resp_body
    assert server.records[0][5] == "EmulatorUnreachable" and server.records[0][7] is None
    assert server.offers == []


def test_observers_without_shadow():
    server = Stub()
    pipeline.run(server, make())
    assert server.offers == []


def test_custom_step_on_a_real_proxy(aws, proxy):  # noqa: F811
    pytest.importorskip("boto3")

    def teapot(server, ex):
        if ex.ident.service == "sqs":
            ex.status, ex.resp_body, ex.error = 418, b"{}", "Teapot"

    proxy.steps.insert(1, teapot)

    client(proxy, "dynamodb").put_item(TableName="orders", Item={"id": {"S": "1"}})
    with pytest.raises(ClientError):
        client(proxy, "sqs", attempts=1).list_queues()
    assert ops(proxy) == [
        ("dynamodb", "PutItem", 200, None, None),
        ("sqs", "ListQueues", 418, "Teapot", None),
    ]
