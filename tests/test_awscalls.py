"""Recognising AWS calls from the requests botocore really sends."""

import json
from urllib.parse import urlsplit

import pytest

boto3 = pytest.importorskip("boto3")

from awsemu import awscalls as ac  # noqa: E402


class _Stop(Exception):
    pass


def request_of(service, operation, **params):
    """The HTTP request botocore would send, as (method, path, headers, body)."""
    sent = []

    def capture(request, **_):
        sent.append(request)
        raise _Stop

    client = boto3.client(
        service,
        region_name="us-east-1",
        endpoint_url="https://127.0.0.1:9000",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    client.meta.events.register("before-send", capture)
    with pytest.raises(_Stop):
        getattr(client, operation)(**params)
    r = sent[0]
    headers = {k.lower(): v.decode() if isinstance(v, bytes) else v for k, v in r.headers.items()}
    url = urlsplit(r.url)
    body = r.body
    if hasattr(body, "read"):
        body = body.read()
    if isinstance(body, str):
        body = body.encode()
    return r.method, url.path + (f"?{url.query}" if url.query else ""), headers, body or b""


def identify(service, operation, **params):
    i = ac.identify(*request_of(service, operation, **params))
    return i.service, i.operation, i.resource, i.protocol


@pytest.fixture(autouse=True)
def _cache(isolated_home):
    ac._rest.clear()  # each test builds the REST tables itself (a cached table hides a broken builder)


@pytest.mark.parametrize(
    "service, operation, params, expected",
    [
        (
            "dynamodb",
            "put_item",
            {"TableName": "orders", "Item": {"id": {"S": "1"}}},
            ("dynamodb", "PutItem", "orders", "json"),
        ),
        ("dynamodbstreams", "list_streams", {}, ("dynamodbstreams", "ListStreams", "", "json")),
        (
            "sqs",
            "send_message",
            {"QueueUrl": "https://127.0.0.1:9000/000000000000/jobs", "MessageBody": "x"},
            ("sqs", "SendMessage", "jobs", "json"),
        ),
        (
            "sns",
            "publish",
            {"TopicArn": "arn:aws:sns:us-east-1:000000000000:alerts", "Message": "x"},
            ("sns", "Publish", "alerts", "query"),
        ),
        (
            "s3",
            "put_object",
            {"Bucket": "b1", "Key": "dir/k.txt", "Body": b"x"},
            ("s3", "PutObject", "b1/dir/k.txt", "rest-xml"),
        ),
        (
            "s3",
            "copy_object",
            {"Bucket": "b1", "Key": "k2", "CopySource": "b1/k"},
            ("s3", "CopyObject", "b1/k2", "rest-xml"),
        ),
        (
            "s3",
            "upload_part",
            {"Bucket": "b1", "Key": "k", "UploadId": "u", "PartNumber": 1, "Body": b"x"},
            ("s3", "UploadPart", "b1/k", "rest-xml"),
        ),
        ("s3", "list_objects_v2", {"Bucket": "b1"}, ("s3", "ListObjectsV2", "b1", "rest-xml")),
        ("s3", "list_objects", {"Bucket": "b1"}, ("s3", "ListObjects", "b1", "rest-xml")),
        ("s3", "list_buckets", {}, ("s3", "ListBuckets", "", "rest-xml")),
        ("s3", "head_object", {"Bucket": "b1", "Key": "a b+c"}, ("s3", "HeadObject", "b1/a b+c", "rest-xml")),
        (
            "s3",
            "delete_objects",
            {"Bucket": "b1", "Delete": {"Objects": [{"Key": "a"}]}},
            ("s3", "DeleteObjects", "b1", "rest-xml"),
        ),
        ("lambda", "invoke", {"FunctionName": "fn1"}, ("lambda", "Invoke", "fn1", "rest-json")),
        ("lambda", "list_functions", {}, ("lambda", "ListFunctions", "", "rest-json")),
        (
            "stepfunctions",
            "start_execution",
            {"stateMachineArn": "arn:aws:states:us-east-1:0:stateMachine:flow"},
            ("stepfunctions", "StartExecution", "flow", "json"),
        ),
        ("logs", "create_log_group", {"logGroupName": "app"}, ("logs", "CreateLogGroup", "app", "json")),
        ("events", "list_rules", {"EventBusName": "default"}, ("events", "ListRules", "default", "json")),
        (
            "kinesis",
            "put_record",
            {"StreamName": "st", "Data": b"x", "PartitionKey": "p"},
            ("kinesis", "PutRecord", "st", "json"),
        ),
        ("sts", "get_caller_identity", {}, ("sts", "GetCallerIdentity", "", "query")),
        (
            "iam",
            "create_role",
            {"RoleName": "r", "AssumeRolePolicyDocument": "{}"},
            ("iam", "CreateRole", "r", "query"),
        ),
        ("ec2", "describe_instances", {}, ("ec2", "DescribeInstances", "", "ec2")),
        (
            "secretsmanager",
            "get_secret_value",
            {"SecretId": "db/pass"},
            ("secretsmanager", "GetSecretValue", "db/pass", "json"),
        ),
        ("apigateway", "get_rest_apis", {}, ("apigateway", "GetRestApis", "", "rest-json")),
        ("apigatewayv2", "get_apis", {}, ("apigatewayv2", "GetApis", "", "rest-json")),
        ("ssm", "get_parameter", {"Name": "/a/b"}, ("ssm", "GetParameter", "/a/b", "json")),
    ],
)
def test_identify(service, operation, params, expected):
    assert identify(service, operation, **params) == expected


def test_identify_names_calls_to_a_deployed_api():
    i = ac.identify("GET", "/dev/hello?x=1", {"host": "ab12cd.execute-api.us-east-1.amazonaws.com"}, b"")
    assert (i.service, i.operation, i.resource) == ("execute-api", "GET /dev/hello", "ab12cd")


def test_identify_query_body_over_1mb():
    raw = {"Data": b"x" * 1_500_000}  # about 2 MB once base64-encoded
    assert identify("ses", "send_raw_email", RawMessage=raw) == ("ses", "SendRawEmail", "", "query")


def test_cloudwatch_cbor_or_other_protocol():
    service, op, _, protocol = identify("cloudwatch", "list_metrics")
    assert (service, op) == ("cloudwatch", "ListMetrics")
    assert protocol in ("smithy-rpc-v2-cbor", "json", "query")


def test_presigned_url():
    s3 = boto3.client(
        "s3",
        region_name="us-east-1",
        endpoint_url="https://127.0.0.1:9000",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    url = urlsplit(s3.generate_presigned_url("get_object", Params={"Bucket": "b1", "Key": "k"}))
    i = ac.identify("GET", f"{url.path}?{url.query}", {}, b"")
    assert (i.service, i.operation, i.resource) == ("s3", "GetObject", "b1/k")


def test_tables_are_cached(monkeypatch):
    ac._tables = None
    ac.tables()
    assert ac._cache_file().exists()
    ac._tables = None
    monkeypatch.setattr(ac, "_loader", lambda: (_ for _ in ()).throw(AssertionError("not cached")))
    assert "dynamodb" in ac.tables().signing


def test_unsigned_request_is_unknown_but_harmless():
    i = ac.identify("GET", "/__admin/health", {}, b"")
    assert (i.service, i.operation) == ("", "")


@pytest.mark.parametrize(
    "status, headers, body, code",
    [
        (200, {}, b"{}", None),
        (400, {"x-amzn-errortype": "ResourceNotFoundException:http://internal"}, b"", "ResourceNotFoundException"),
        (
            400,
            {},
            b'{"__type":"com.amazonaws.dynamodb.v20120810#ConditionalCheckFailedException"}',
            "ConditionalCheckFailedException",
        ),
        (404, {}, b"<Error><Code>NoSuchKey</Code><Message>x</Message></Error>", "NoSuchKey"),
        (
            400,
            {},
            b"<ErrorResponse><Error><Type>Sender</Type><Code>Throttling</Code></Error></ErrorResponse>",
            "Throttling",
        ),
        (
            403,
            {"x-amzn-query-error": "AWS.SimpleQueueService.NonExistentQueue;Sender"},
            b"",
            "AWS.SimpleQueueService.NonExistentQueue",
        ),
        (500, {}, b"", "HTTP500"),
    ],
)
def test_error_code(status, headers, body, code):
    assert ac.error_code(status, headers, body) == code


# --- found by mutation testing (mutmut) ---------------------------------------------


def auth(name):
    return {
        "authorization": f"AWS4-HMAC-SHA256 Credential=AKIA/20240101/us-east-1/{name}/aws4_request, "
        "SignedHeaders=host, Signature=abc"
    }


def test_tables_are_built_from_the_models_and_cached(monkeypatch):
    monkeypatch.setattr(ac, "_tables", None)
    ac._cache_file().parent.mkdir(parents=True)  # the folder may exist already
    t = ac.tables()
    assert ac._tables is t and ac.tables() is t
    assert "s3control" in t.signing["s3"]  # signs as "s3" (its endpoint prefix is another)
    for signing, names in t.signing.items():
        assert names == sorted(names, key=lambda n: (n != signing, len(n), n)), signing
    assert t.signing["states"] == ["stepfunctions"]
    assert t.signing["dynamodb"][0] == "dynamodb"  # the service named like its signing name first
    assert t.target["DynamoDB_20120810"] == "dynamodb"
    assert t.protocol["s3"] == "rest-xml" and t.protocol["dynamodb"] == "json"
    assert t.protocol["lambda"] == "rest-json"
    cache = ac._cache_file()
    assert cache.parent.name == "proxy" and cache.name.startswith("botocore-") and cache.suffix == ".json"
    assert json.loads(cache.read_text(encoding="utf-8")) == {
        "signing": t.signing,
        "target": t.target,
        "protocol": t.protocol,
    }


class _FakeLoader:
    def __init__(self, model):
        self.model = model
        self.loaded = []

    def load_service_model(self, service, kind):
        assert kind == "service-2"
        self.loaded.append(service)
        return self.model


FAKE_MODEL = {
    "operations": {
        "Deep": {
            "http": {"method": "POST", "requestUri": "/things/{Id}/sub/{Key+}?list=x&flag"},
            "input": {"shape": "DeepInput"},
        },
        "NoUri": {"http": {"method": "GET"}},
        "Root": {"http": {"requestUri": "/"}},
        "Plain": {"http": {"method": "PUT", "requestUri": "/things/{Id-x}/"}, "input": {"shape": "Missing"}},
    },
    "shapes": {
        "DeepInput": {
            "required": ["H", "Q", "B", "Named", "Unknown"],
            "members": {
                "H": {"location": "header", "locationName": "X-Thing"},
                "Q": {"location": "querystring"},
                "B": {},
                "Named": {"location": "querystring", "locationName": "named-q"},
            },
        }
    },
}


def test_rest_ops_are_read_from_the_model_most_specific_first(monkeypatch):
    loader = _FakeLoader(FAKE_MODEL)
    monkeypatch.setattr(ac, "_loader", lambda: loader)
    monkeypatch.setitem(ac._rest, "fake", None)
    ac._rest.pop("fake")
    ops = ac._rest_ops("fake")
    assert [o[4] for o in ops] == ["Deep", "Plain", "Root"]
    deep, plain, root = ops
    assert deep[0] == "POST" and plain[0] == "PUT" and root[0] == "GET"
    assert deep[1].pattern == "^/things/(?P<Id>[^/]+)/sub/(?P<Key>.+)/?$"
    assert plain[1].pattern == "^/things/(?P<Id_x>[^/]+)/?$"
    assert root[1].pattern == "^/?$"
    assert deep[2] == [
        ("query", "list", "x"),
        ("query", "flag", None),
        ("header", "x-thing", None),
        ("query", "Q", None),
        ("query", "named-q", None),
    ]
    assert plain[2] == [] and root[2] == []
    assert (deep[3], plain[3], root[3]) == (13 + 500, 9, 1)
    assert ac._rest_ops("fake") is ops and loader.loaded == ["fake"]  # cached


def test_rest_matching_uses_the_required_parts():
    cases = [
        ("s3", "GET", "/b", {"list-type": "2"}, {}, "ListObjectsV2"),
        ("s3", "GET", "/b", {}, {}, "ListObjects"),
        ("s3", "PUT", "/b/k", {}, {"x-amz-copy-source": "/a/b"}, "CopyObject"),
        ("s3", "PUT", "/b/k", {}, {}, "PutObject"),
        ("s3", "PUT", "/b/k", {"partNumber": "1", "uploadId": "u"}, {}, "UploadPart"),
    ]
    for service, method, path, query, headers, op in cases:
        assert ac._match_rest(service, method, path, query, headers)[0] == op
    assert ac._match_rest("s3", "GET", "/b/a%20b/c", {}, {})[1] == {"Bucket": "b", "Key": "a b/c"}
    assert ac._match_rest("s3", "POST", "/b/k", {}, {}) is None
    assert ac._match_rest("no-such-service", "GET", "/", {}, {}) is None


def test_short_names():
    assert ac._short("arn:aws:sns:us-east-1:123:topic") == "topic"
    assert ac._short("arn:aws:lambda:us-east-1:123:function:fn:alias") == "alias"
    assert ac._short("arn:aws:a:b:c:d:e:") == "d:e:"  # nothing after the last separator: keep the rest
    assert ac._short("http://sqs.local/123/queue") == "queue"
    assert ac._short("https://sqs.local/123/queue/") == "queue"
    assert ac._short("plain") == "plain"


def test_resource_takes_text_values_only_and_cuts_at_200():
    assert ac._resource({"TableName": 5, "QueueUrl": "https://h/q"}) == "q"
    assert ac._resource({"TableName": "", "QueueUrl": "q"}) == "q"
    assert ac._resource({"TableName": "x" * 300}) == "x" * 200
    assert ac._resource({"Bucket": "b", "Key": "k"}) == "b/k"
    assert ac._resource({"Bucket": "b"}) == "b"
    assert ac._resource({}) == ""


def test_signing_name_from_header_presigned_query_or_sigv2():
    assert ac.signing_name(auth("sqs"), {}) == "sqs"
    assert ac.signing_name({}, {"X-Amz-Credential": "AKIA/20240101/us-east-1/s3/aws4_request"}) == "s3"
    assert ac.signing_name({}, {"x-amz-credential": "AKIA/20240101/us-east-1/s3/aws4_request"}) == ""
    assert ac.signing_name({}, {"AWSAccessKeyId": "k", "Signature": "s"}) == "s3"
    assert ac.signing_name({}, {"AWSAccessKeyId": "k"}) == ""
    assert ac.signing_name({}, {"Signature": "s"}) == ""


def test_identify_unknown_signing_name_and_target_prefix():
    assert ac.identify("POST", "/", auth("brand-new"), b"").service == "brand-new"
    assert ac.identify("POST", "/", auth("brand-new"), b"").protocol == "rest-json"
    assert ac.identify("POST", "/", {}, b"").service == ""
    headers = {**auth("dynamodb"), "x-amz-target": "Weird.Op"}
    i = ac.identify("POST", "/", headers, b"")
    assert (i.service, i.operation, i.protocol) == ("dynamodb", "Op", "json")
    headers["x-amz-target"] = "com.amazonaws.Some.Thing.Op"
    assert ac.identify("POST", "/", headers, b"").operation == "Op"


def _json_body(size):
    head = b'{"TableName":"t","pad":"'
    tail = b'"}'
    return head + b"x" * (size - len(head) - len(tail)) + tail


@pytest.mark.parametrize("size, resource", [(999_999, "t"), (1_000_000, ""), (1_000_001, "")])
def test_identify_reads_json_bodies_under_1mb(size, resource):
    headers = {**auth("dynamodb"), "x-amz-target": "DynamoDB_20120810.PutItem"}
    assert ac.identify("POST", "/", headers, _json_body(size)).resource == resource


@pytest.mark.parametrize(
    "service, target, body, resource",
    [
        ("ecr", "AmazonEC2ContainerRegistry_V20150921.DescribeImages", {"repositoryName": "app/web"}, "app/web"),
        ("ecs", "AmazonEC2ContainerServiceV20141113.CreateCluster", {"clusterName": "dev"}, "dev"),
        ("ecs", "AmazonEC2ContainerServiceV20141113.ListServices", {"cluster": "arn:aws:ecs:r:1:cluster/dev"}, "dev"),
        ("glue", "AWSGlue.GetTable", {"DatabaseName": "analytics", "Name": "clicks"}, "analytics"),
        ("glue", "AWSGlue.GetDatabase", {"Name": "analytics"}, "analytics"),
        ("athena", "AmazonAthena.StartQueryExecution", {"QueryString": "SELECT 1", "WorkGroup": "wg1"}, "wg1"),
    ],
)
def test_identify_names_the_repository_cluster_database_or_workgroup(service, target, body, resource):
    headers = {**auth(service), "x-amz-target": target}
    found = ac.identify("POST", "/", headers, json.dumps(body).encode())
    assert (found.service, found.resource) == (service, resource)


@pytest.mark.parametrize(
    "service, operation, params, expected",
    [
        (
            "acm",
            "describe_certificate",
            {"CertificateArn": "arn:aws:acm:us-east-1:000000000000:certificate/abc-1"},
            ("acm", "DescribeCertificate", "abc-1", "json"),
        ),
        (
            "acm",
            "request_certificate",
            {"DomainName": "a.example.com"},
            ("acm", "RequestCertificate", "a.example.com", "json"),
        ),
        ("route53", "get_hosted_zone", {"Id": "Z123"}, ("route53", "GetHostedZone", "Z123", "rest-xml")),
        (
            "route53",
            "list_resource_record_sets",
            {"HostedZoneId": "Z123"},
            ("route53", "ListResourceRecordSets", "Z123", "rest-xml"),
        ),
        (
            "cloudwatch",
            "put_metric_alarm",
            {"AlarmName": "hot", "EvaluationPeriods": 1, "ComparisonOperator": "GreaterThanThreshold"},
            ("cloudwatch", "PutMetricAlarm", "hot", "json"),
        ),
        (
            "cloudwatch",
            "set_alarm_state",
            {"AlarmName": "hot", "StateValue": "OK", "StateReason": "x"},
            ("cloudwatch", "SetAlarmState", "hot", "json"),
        ),
    ],
)
def test_identify_names_the_certificate_zone_or_alarm(service, operation, params, expected):
    assert identify(service, operation, **params) == expected


@pytest.mark.parametrize(
    "service, operation, params, expected",
    [
        (
            "s3tables",
            "create_namespace",
            {"tableBucketARN": "arn:aws:s3tables:us-east-1:000000000000:bucket/lake", "namespace": ["sales"]},
            ("s3tables", "CreateNamespace", "lake", "rest-json"),
        ),
        # S3 Vectors and a new table bucket's name travel in the body, which rest-json calls don't read
        ("s3tables", "create_table_bucket", {"name": "lake"}, ("s3tables", "CreateTableBucket", "", "rest-json")),
        (
            "s3vectors",
            "get_index",
            {"vectorBucketName": "embeddings", "indexName": "docs"},
            ("s3vectors", "GetIndex", "", "rest-json"),
        ),
        ("xray", "get_groups", {}, ("xray", "GetGroups", "", "rest-json")),
    ],
)
def test_identify_names_the_table_bucket_where_the_url_has_it(service, operation, params, expected):
    assert identify(service, operation, **params) == expected


def test_identify_cbor_by_path_or_header():
    i = ac.identify("POST", "/service/CloudWatch/operation/ListMetrics", auth("monitoring"), b"")
    assert (i.protocol, i.operation) == ("smithy-rpc-v2-cbor", "ListMetrics")
    i = ac.identify("POST", "/other", {**auth("monitoring"), "smithy-protocol": "rpc-v2-cbor"}, b"")
    assert (i.protocol, i.operation) == ("smithy-rpc-v2-cbor", "")
    i = ac.identify("POST", "/other", {**auth("monitoring"), "smithy-protocol": "RPC-V2-CBOR"}, b"")
    assert i.protocol != "smithy-rpc-v2-cbor"


FORM = {"content-type": "application/x-www-form-urlencoded"}
TOPIC = b"TopicArn=arn%3Aaws%3Asns%3Aus-east-1%3A1%3Atopic"


def test_identify_query_action_from_the_form_or_the_query_string():
    i = ac.identify("POST", "/", {**auth("sns"), **FORM}, b"Action=Publish&" + TOPIC)
    assert (i.service, i.operation, i.resource, i.protocol) == ("sns", "Publish", "topic", "query")
    i = ac.identify("POST", "/?Action=ListTopics", auth("sns"), b"")
    assert (i.operation, i.protocol) == ("ListTopics", "query")
    assert ac.identify("GET", "/?action=ListTopics", auth("sns"), b"").operation == ""
    assert ac.identify("GET", "/?ACTION=ListTopics", auth("sns"), b"").operation == ""
    assert ac.identify("GET", "/", auth("ec2"), b"Action=Evil").operation == ""  # not a form
    assert ac.identify("POST", "/", {**auth("ec2"), **FORM}, b"Action=DescribeInstances").protocol == "ec2"


def test_identify_form_bodies_with_bad_bytes():
    i = ac.identify("POST", "/", {**auth("sns"), **FORM}, b"Action=Publish&Bad=\xff\xfe&" + TOPIC)
    assert (i.operation, i.resource) == ("Publish", "topic")


@pytest.mark.parametrize("size, resource", [(999_999, "topic"), (1_000_000, "topic"), (1_000_001, "topic")])
def test_identify_big_form_bodies_are_cut_but_keep_the_first_parameters(size, resource):
    head = b"Action=Publish&" + TOPIC + b"&Pad="
    tail = b"&Name=late"
    body = head + b"x" * (size - len(head) - len(tail)) + tail
    assert len(body) == size
    i = ac.identify("POST", "/", {**auth("sns"), **FORM}, body)
    assert (i.operation, i.resource) == ("Publish", resource)


def test_identify_big_form_bodies_lose_what_comes_after_the_first_64k():
    late = b"Action=Publish&Pad=" + b"x" * 70_000 + b"&" + TOPIC
    for size in (999_999, 1_000_000):
        body = late + b"&Z=" + b"y" * (size - len(late) - 3)
        assert len(body) == size
        expected = "topic" if size < 1_000_000 else ""
        assert ac.identify("POST", "/", {**auth("sns"), **FORM}, body).resource == expected


def test_identify_protocol_of_rest_style_requests(monkeypatch):
    tables = ac._Tables(
        signing={"s3": ["s3"], "route53": ["route53"], "jsonish": ["jsonish"], "q": ["q"]},
        protocol={"s3": "json", "jsonish": "json", "q": "query", "route53": ""},
    )
    monkeypatch.setattr(ac, "_tables", tables)
    for name, protocol in (("s3", "rest-xml"), ("route53", "rest-xml"), ("jsonish", "rest-json"), ("q", "rest-json")):
        assert ac.identify("GET", "/nothing/here", auth(name), b"").protocol == protocol, name
    tables.protocol["jsonish"] = "rest-xml"
    assert ac.identify("GET", "/nothing/here", auth("jsonish"), b"").protocol == "rest-xml"
    tables.protocol["s3"] = "rest-json"
    assert ac.identify("GET", "/nothing/here", auth("s3"), b"").protocol == "rest-json"


def test_error_code_status_boundaries_and_header_forms():
    assert ac.error_code(299, {}, b"") is None
    assert ac.error_code(300, {}, b"") == "HTTP300"
    assert ac.error_code(400, {"x-amzn-errortype": "a#b#Err:x:y;z"}, b"") == "Err"
    assert ac.error_code(400, {"x-amzn-errortype": "Err;Sender;more"}, b"") == "Err"
    assert ac.error_code(400, {"x-amzn-errortype": "Err"}, b"") == "Err"


def test_error_code_from_json_bodies():
    def code(body):
        return ac.error_code(400, {}, body)

    assert code(b'  \n{"__type":"X"}') == "X"
    assert code(b'{"code":"C"}') == "C"
    assert code(b'{"Code":"D"}') == "D"
    assert code(b'{"__type":"ns#a#Err:x:y"}') == "Err"
    assert code(b'{"__type":"Plain"}') == "Plain"
    assert code(b'{"__type":"Plain:detail"}') == "Plain"
    assert code(b'{"other":1}') == "HTTP400"
    assert code(b'{"__type": ') == "HTTP400"


@pytest.mark.parametrize("size, code", [(255_999, "X"), (256_000, "HTTP400")])
def test_error_code_ignores_huge_bodies(size, code):
    head, tail = b'{"__type":"X","pad":"', b'"}'
    body = head + b"x" * (size - len(head) - len(tail)) + tail
    assert ac.error_code(400, {}, body) == code


def test_error_code_from_xml_with_bad_bytes():
    assert ac.error_code(400, {}, b"<Error><Code>Bad\xffCode</Code></Error>") == "Bad�Code"


def test_request_id_from_each_header():
    assert ac.request_id({"x-amzn-requestid": "a", "x-amz-request-id": "b", "x-amz-id-2": "c"}) == "a"
    assert ac.request_id({"x-amz-request-id": "b", "x-amz-id-2": "c"}) == "b"
    assert ac.request_id({"x-amz-id-2": "c"}) == "c"
    assert ac.request_id({}) is None


def test_rest_ops_cope_with_models_that_leave_things_out(monkeypatch):
    models = {
        "empty": {},
        "bare": {
            "operations": {
                "NoHttp": {},
                "NoInput": {"http": {"requestUri": "/x"}},
                "NoShape": {"http": {"requestUri": "/y"}, "input": {}},
            }
        },
        "membersless": {
            "operations": {"Op": {"http": {"requestUri": "/z"}, "input": {"shape": "In"}}},
            "shapes": {"In": {"required": ["A"]}},
        },
        "noshapes": {"operations": {"Op": {"http": {"requestUri": "/z"}, "input": {"shape": "In"}}}},
    }
    monkeypatch.setattr(ac, "_loader", lambda: type("L", (), {"load_service_model": lambda self, s, k: models[s]})())
    for service in models:
        monkeypatch.setitem(ac._rest, service, [])
        ac._rest.pop(service)
    assert ac._rest_ops("empty") == []
    assert [(o[0], o[4]) for o in ac._rest_ops("bare")] == [("GET", "NoInput"), ("GET", "NoShape")]
    assert [o[2] for o in ac._rest_ops("membersless")] == [[]]
    assert [o[2] for o in ac._rest_ops("noshapes")] == [[]]
