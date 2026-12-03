"""Fault rules, and error responses the SDK reads as the real thing."""

import json
import random
import re
import uuid

import pytest

from awsemu import faults as f


@pytest.mark.parametrize(
    "spec, expected",
    [
        ("dynamodb=throttle@10%", dict(service="dynamodb", operation="*", error="throttle", rate=0.1)),
        ("s3=latency:500ms", dict(service="s3", latency_ms=500, rate=1.0)),
        ("s3=2s", dict(latency_ms=2000)),
        ("s3:GetObject=503@50%", dict(operation="GetObject", status=503, rate=0.5)),
        ("sqs:Send*=reset@0.05", dict(operation="Send*", reset=True, rate=0.05)),
        (
            "lambda:Invoke=latency:2s,TooManyRequestsException@20%x3",
            dict(latency_ms=2000, error="TooManyRequestsException", rate=0.2, times=3),
        ),
        ("*=InternalFailure:500@1%", dict(service="*", error="InternalFailure", status=500, rate=0.01)),
        ("sqs=AWS.SimpleQueueService.NonExistentQueue", dict(error="AWS.SimpleQueueService.NonExistentQueue")),
        ("s3 = 503 x2", dict(status=503, times=2)),
        ("dynamodb:PutItem[orders]=throttle", dict(operation="PutItem", resource="orders", error="throttle")),
        ("s3[uploads-*]=503 for 30s", dict(service="s3", operation="*", resource="uploads-*", duration_s=30)),
        ("sqs=throttle for 2m @50%", dict(duration_s=120, rate=0.5)),
        ("sqs=throttle@50%x3for500ms", dict(duration_s=0.5, rate=0.5, times=3)),
    ],
)
def test_parse(spec, expected):
    fault = f.parse(spec)
    for key, value in expected.items():
        assert getattr(fault, key) == value, key


@pytest.mark.parametrize(
    "spec",
    [
        "dynamodb",
        "dynamodb=",
        "dynamodb=@10%",
        "s3=200",
        "s3=latency:fast",
        "s3=503@150%",
        "s3=503@0%",
        "s3=bad code!",
        "s3[=503",
        "s3:Get[a]x=503",
        "s3=503 for 0s",
    ],
)
def test_parse_rejects(spec):
    with pytest.raises(f.FaultError):
        f.parse(spec)


def test_matching_is_case_insensitive_with_globs():
    rule = f.parse("DynamoDB:put*=throttle")
    assert rule.matches("dynamodb", "PutItem")
    assert not rule.matches("dynamodb", "GetItem")
    assert not rule.matches("s3", "PutObject")


def test_decide_rates_times_and_first_error_wins():
    rules = [f.parse("s3=latency:100ms"), f.parse("s3=503x2"), f.parse("s3=InternalError"), f.parse("sqs=throttle@50%")]
    faults = f.FaultSet(rules, rng=random.Random(7))
    first = faults.decide("s3", "GetObject")
    assert first.latency_ms == 100 and first.error.spec == "s3=503x2"
    assert first.label == "s3=latency:100ms + s3=503x2"
    faults.decide("s3", "GetObject")
    third = faults.decide("s3", "GetObject")  # the 503 rule ran out
    assert third.error.spec == "s3=InternalError"
    hits = sum(bool(faults.decide("sqs", "SendMessage").error) for _ in range(1000))
    assert 400 < hits < 600
    assert faults.decide("dynamodb", "PutItem").label is None


@pytest.mark.parametrize(
    "spec, service, protocol, code, status",
    [
        ("x=throttle", "dynamodb", "json", "ThrottlingException", 400),
        ("x=throttle", "s3", "rest-xml", "SlowDown", 503),
        ("x=throttle", "lambda", "rest-json", "TooManyRequestsException", 429),
        ("x=throttle", "bedrock", "rest-json", "ThrottlingException", 429),  # what its model defines
        ("x=throttle", "s3vectors", "rest-json", "TooManyRequestsException", 429),
        ("x=throttle", "execute-api", "rest-json", "TooManyRequestsException", 429),  # no such botocore model
        ("x=throttle", "sns", "query", "Throttling", 400),
        ("x=throttle", "ec2", "ec2", "RequestLimitExceeded", 503),
        ("x=500", "s3", "rest-xml", "InternalError", 500),
        ("x=503", "dynamodb", "json", "ServiceUnavailable", 503),
        ("x=InternalFailure", "sqs", "json", "InternalFailure", 500),
        ("x=ConditionalCheckFailedException", "dynamodb", "json", "ConditionalCheckFailedException", 400),
        ("x=Custom:418", "dynamodb", "json", "Custom", 418),
    ],
)
def test_code_and_status(spec, service, protocol, code, status):
    assert f.code_and_status(f.parse(spec), service, protocol) == (code, status)


def test_cbor_map():
    assert f.cbor_map({"a": "b"}) == bytes([0xA1, 0x61, ord("a"), 0x61, ord("b")])
    long = "x" * 30
    assert f.cbor_map({"k": long})[3:5] == bytes([0x78, 30])


botocore = pytest.importorskip("botocore")


@pytest.mark.parametrize(
    "service, operation, protocol",
    [
        ("dynamodb", "PutItem", "json"),
        ("sqs", "SendMessage", "json"),
        ("lambda", "Invoke", "rest-json"),
        ("sns", "Publish", "query"),
        ("ec2", "DescribeInstances", "ec2"),
        ("s3", "GetObject", "rest-xml"),
        ("cloudwatch", "ListMetrics", "smithy-rpc-v2-cbor"),
    ],
)
def test_botocore_reads_the_injected_error_and_retries_throttling(service, operation, protocol):
    import botocore.session
    from botocore.parsers import create_parser
    from botocore.retries.standard import ThrottledRetryableChecker

    model = botocore.session.get_session().get_service_model(service)
    shape = model.operation_model(operation).output_shape
    code, status = f.code_and_status(f.parse("x=throttle"), service, protocol)
    status, headers, body = f.error_response(
        code, status, protocol, "Injected by awsemu proxy", "application/x-amz-json-1.0"
    )
    response = {"status_code": status, "headers": {k.lower(): v for k, v in headers.items()}, "body": body}
    parsed = create_parser(protocol).parse(response, shape)
    assert parsed["Error"]["Code"] == code
    assert code in ThrottledRetryableChecker._THROTTLED_ERROR_CODES or status in (500, 502, 503, 504)


def test_resource_rules_match_the_named_resource():
    rule = f.parse("dynamodb:PutItem[orders]=throttle")
    assert rule.matches("dynamodb", "PutItem", "orders")
    assert not rule.matches("dynamodb", "PutItem", "users")
    assert not rule.matches("dynamodb", "PutItem", "")
    bucket = f.parse("s3[uploads-*]=503")
    assert bucket.matches("s3", "PutObject", "uploads-2026/cat.jpg")  # the bucket of bucket/key
    assert bucket.matches("s3", "ListObjectsV2", "uploads-2026")
    assert not bucket.matches("s3", "PutObject", "photos/uploads-1")
    assert f.parse("s3[photos/raw/*]=503").matches("s3", "GetObject", "photos/raw/a.jpg")
    faults = f.FaultSet([rule])
    assert faults.decide("dynamodb", "PutItem", "users").error is None
    assert faults.decide("dynamodb", "PutItem", "orders").error is rule


def test_a_timed_rule_stops_and_says_how_long_is_left(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(f.time, "time", lambda: now[0])
    rule = f.parse("s3=503 for 30s")
    faults = f.FaultSet([rule])
    assert faults.decide("s3", "GetObject").error is rule
    now[0] += 10
    assert rule.as_dict()["remaining_s"] == 20 and rule.as_dict()["active"]
    now[0] += 21
    assert faults.decide("s3", "GetObject").error is None  # the outage is over
    assert rule.as_dict()["active"] is False and rule.as_dict()["remaining_s"] == 0


# --- found by mutation testing (mutmut) ---------------------------------------------


def test_matches_defaults_and_empty_names():
    assert not f.Fault(resource="XXXX").matches("s3", "GetObject")
    assert not f.Fault(resource="XXXX").matches("s3", "GetObject", "")
    assert not f.Fault(service="XXXX").matches("", "GetObject")
    assert not f.Fault(operation="XXXX").matches("s3", "")
    assert f.Fault().matches("", "")


def test_a_bucket_rule_matches_the_part_before_the_first_slash_only():
    assert f.parse("s3[bucket]=503").matches("s3", "GetObject", "bucket/a/b")
    assert f.parse("s3[bucket/a/*]=503").matches("s3", "GetObject", "bucket/a/b/c")  # the full name still matches
    assert not f.parse("s3[a]=503").matches("s3", "GetObject", "b/a")


def test_remaining_s_uses_the_time_it_is_given_and_rounds_to_a_tenth(monkeypatch):
    monkeypatch.setattr(f.time, "time", lambda: 1000.0)
    rule = f.parse("s3=503 for 30s")
    assert rule.remaining_s(now=1010.0) == 20.0
    assert rule.remaining_s(now=2000.0) == 0.0
    monkeypatch.setattr(f.time, "time", lambda: 1000.0 + 5.26)
    assert rule.as_dict()["remaining_s"] == 24.7


@pytest.mark.parametrize("status, ok", [("399", False), ("400", True), ("599", True), ("600", False)])
def test_injected_statuses_are_400_to_599(status, ok):
    if ok:
        assert f.parse(f"s3={status}").status == int(status)
    else:
        with pytest.raises(f.FaultError, match=f"'{status}' in 's3={status}': an injected status must be 400-599"):
            f.parse(f"s3={status}")


@pytest.mark.parametrize(
    "spec, message",
    [
        ("dynamodb", "'dynamodb' isn't a fault rule; expected TARGET=EFFECT[@RATE], like dynamodb=throttle@10% or s3="),
        (
            "a:b[c]x=503",
            "'a:b[c]x' in 'a:b[c]x=503' isn't a target: use service, service:Operation or service:Operation[r",
        ),
        ("s3=3601s", "latency in 's3=3601s' is too long: the most is 1 hour"),
        ("s3=3000s,700s", "latency in 's3=3000s,700s' adds up to more than 1 hour"),
        ("s3=latency:500", "'latency:500' in 's3=latency:500': latency needs a unit"),
        ("s3=delay:500", "'delay:500' in 's3=delay:500': latency needs a unit"),
        (
            "s3=bad!",
            "'bad!' in 's3=bad!' isn't an effect: use latency:500ms, throttle, reset, a status like 503, or an",
        ),
        ("s3=Foo:199", "'199' in 's3=Foo:199': an injected status must be 400-599"),
        ("s3=503@1.2.3", "rate '1.2.3' in 's3=503@1.2.3' isn't a number"),
        ("s3=503@150%", "rate in 's3=503@150%' must be between 0% and 100%"),
        ("s3=503x0", "'x0' in 's3=503x0': times must be between 1 and 1000000000"),
        ("s3=503x1000000001", "times must be between 1 and 1000000000"),
        ("s3=503x99999999999", "times must be between 1 and 1000000000"),
        ("s3=503 for 0s", "'for' in 's3=503 for 0s' must be longer than 0"),
        ("s3=503 for 400000000s", "'for' in 's3=503 for 400000000s' is too long: the most is 1 year"),
    ],
)
def test_parse_errors_say_what_is_wrong(spec, message):
    with pytest.raises(f.FaultError, match=re.escape(message)):
        f.parse(spec)


def test_parse_limits_are_inclusive():
    assert f.parse("s3=503x1000000000").times == 1_000_000_000  # MAX_TIMES itself
    assert f.parse("s3=503x1").times == 1
    assert f.parse("s3=3600s").latency_ms == 3_600_000
    assert f.parse("s3=503 for 31536000s").duration_s == 365 * 86400
    with pytest.raises(f.FaultError):
        f.parse("s3=503 for 31536001s")


def test_parse_details():
    assert f.parse(":GetObject=503").service == "*"
    assert f.parse("s3=100ms,,200ms").latency_ms == 300  # empty effects are skipped, latencies add up
    assert f.parse("s3=throttle").error == "throttle"
    assert f.parse("s3=1ms,503").status == 503


def test_decide_with_a_known_dice():
    class Dice:
        def __init__(self, value):
            self.value = value

        def random(self):
            return self.value

    def fires(rate, value):
        faults = f.FaultSet([f.parse(f"s3=503@{rate}")], rng=Dice(value))
        return faults.decide("s3", "GetObject").error is not None

    assert fires(0.6, 0.5)
    assert not fires(0.4, 0.5)
    assert not fires(0.5, 0.5)  # random() >= rate is a miss


def test_decide_a_miss_or_an_error_does_not_stop_the_next_rules():
    class Dice:
        def random(self):
            return 0.9

    missed = f.parse("s3=503@10%")
    slow = f.parse("s3=100ms")
    assert f.FaultSet([missed, slow], rng=Dice()).decide("s3", "GetObject").latency_ms == 100
    first, second_reset, slow2 = f.parse("s3=503"), f.parse("s3=reset"), f.parse("s3=50ms")
    decision = f.FaultSet([first, second_reset, slow2]).decide("s3", "GetObject")
    assert decision.error is first and decision.latency_ms == 50
    assert (first.hits, second_reset.hits, slow2.hits) == (1, 0, 1)
    assert decision.rules == ("s3=503", "s3=50ms")
    only_status = f.parse("s3=throttle")
    reset = f.parse("s3=reset")
    f.FaultSet([only_status, reset]).decide("s3", "GetObject")
    assert reset.hits == 0


def test_a_given_rng_is_used():
    class Dice:
        def random(self):
            return 0.99

    assert f.FaultSet([f.parse("s3=503@50%")], rng=Dice()).decide("s3", "x").error is None


def test_throttle_codes_by_service_and_protocol():
    assert f._throttle("lambda", "json") == ("TooManyRequestsException", 429)
    assert f._throttle("anything", "rest-json") == ("TooManyRequestsException", 429)
    assert f._throttle("dynamodb", "json") == ("ThrottlingException", 400)
    assert f.code_and_status(f.parse("lambda=throttle"), "lambda", "json") == ("TooManyRequestsException", 429)


def test_code_and_status_of_a_bare_status_or_reset():
    assert f.code_and_status(f.parse("s3=reset"), "s3", "json") == ("InternalFailure", 500)
    assert f.code_and_status(f.parse("s3=418"), "s3", "json") == ("HTTP418", 418)


def test_cbor_text_heads():
    assert f._cbor_text("a" * 23)[:1] == bytes([0x60 + 23])
    assert f._cbor_text("a" * 24)[:2] == bytes([0x78, 24])
    assert f._cbor_text("a" * 255)[:2] == bytes([0x78, 255])
    assert f._cbor_text("a" * 256)[:3] == bytes([0x79, 0x01, 0x00])
    assert f._cbor_text("a" * 300)[:3] == bytes([0x79, 0x01, 0x2C])


def _response(protocol, status=503, content_type=""):
    return f.error_response("Boom", status, protocol, "msg", content_type)


def test_error_response_json():
    status, headers, body = _response("json", content_type="application/x-amz-json-1.0")
    assert status == 503
    assert headers["Content-Type"] == "application/x-amz-json-1.0"
    assert headers["x-amzn-ErrorType"] == "Boom"
    assert json.loads(body) == {"__type": "Boom", "message": "msg"}
    assert headers["Content-Length"] == str(len(body))
    assert str(uuid.UUID(headers["x-amzn-RequestId"])) == headers["x-amzn-RequestId"]
    assert _response("json")[1]["Content-Type"] == "application/x-amz-json-1.1"


def test_error_response_rest_json():
    _, headers, body = _response("rest-json")
    assert headers["Content-Type"] == "application/json"
    assert headers["x-amzn-ErrorType"] == "Boom"
    assert json.loads(body) == {"message": "msg", "code": "Boom"}
    assert headers["Content-Length"] == str(len(body))


def test_error_response_cbor():
    _, headers, body = _response("smithy-rpc-v2-cbor")
    assert headers["Content-Type"] == "application/cbor"
    assert headers["smithy-protocol"] == "rpc-v2-cbor"
    assert body == f.cbor_map({"__type": "Boom", "message": "msg"})
    assert headers["Content-Length"] == str(len(body))


def test_error_response_query_and_ec2():
    _, headers, body = _response("query", 500)
    rid = headers["x-amzn-RequestId"]
    assert headers["Content-Type"] == "text/xml"
    assert b"<Type>Receiver</Type>" in body and rid.encode() in body and b"<ErrorResponse>" in body
    assert b"<Type>Sender</Type>" in _response("query", 400)[2]
    assert b"<Type>Sender</Type>" in _response("query", 499)[2]
    assert b"<Type>Receiver</Type>" in _response("query", 501)[2]
    _, ec2_headers, ec2_body = _response("ec2", 500)
    assert ec2_headers["Content-Type"] == "text/xml"
    assert b"<Response><Errors><Error><Code>Boom</Code>" in ec2_body and b"Type>" not in ec2_body
    assert ec2_headers["x-amzn-RequestId"].encode() in ec2_body


def test_error_response_rest_xml():
    _, headers, body = _response("rest-xml")
    assert headers["Content-Type"] == "application/xml"
    assert headers["x-amz-request-id"] == headers["x-amzn-RequestId"]
    assert b"<Error><Code>Boom</Code>" in body
    assert headers["Content-Length"] == str(len(body))


def test_decide_without_a_resource_and_a_rule_with_no_effect():
    assert f.FaultSet([f.parse("s3[XXXX]=503")]).decide("s3", "GetObject").error is None
    with pytest.raises(f.FaultError, match="'s3=,' has no effect"):
        f.parse("s3=,")
    assert f.error_response("Boom", 400, "json", "msg")[1]["Content-Type"] == "application/x-amz-json-1.1"
