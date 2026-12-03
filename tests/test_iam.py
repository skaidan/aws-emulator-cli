"""``awsemu iam policy``: the policy a calls log needs."""

import json

from awsemu import iampolicy as ip
from awsemu import proxy as px
from awsemu.cli import cli


def c(service, operation, resource="", **extra):
    return {"service": service, "operation": operation, "resource": resource, "status": 200, "error": None, **extra}


CALLS = [
    c("dynamodb", "PutItem", "orders"),
    c("dynamodb", "GetItem", "orders"),
    c("dynamodb", "Query", "orders"),
    c("dynamodb", "PutItem", "users"),
    c("dynamodb", "ListTables"),
    c("s3", "PutObject", "photos/a.jpg"),
    c("s3", "HeadObject", "photos/b.jpg"),
    c("s3", "ListObjectsV2", "photos"),
    c("s3", "ListBuckets"),
    c("sqs", "SendMessageBatch", "jobs"),
    c("sqs", "ReceiveMessage", "jobs"),
    c("lambda", "Invoke", "resize"),
    c("ssm", "GetParameter", "/app/db/host"),
    c("secretsmanager", "GetSecretValue", "db/password"),
    c("stepfunctions", "StartExecution", "flow"),
    c("logs", "PutLogEvents", "/aws/lambda/x"),
    c("sts", "GetCallerIdentity"),
    c("", ""),
    c("sqs", "SendMessage", "jobs", error="ThrottlingException", fault="sqs=throttle"),  # still needs it
]


def test_actions_and_arns():
    policy = ip.build(CALLS, region="eu-west-1", account="123456789012")
    a = policy.actions
    assert a["dynamodb:PutItem"] == {
        "arn:aws:dynamodb:eu-west-1:123456789012:table/orders",
        "arn:aws:dynamodb:eu-west-1:123456789012:table/users",
    }
    assert a["dynamodb:ListTables"] == {"*"}
    assert a["s3:PutObject"] == {"arn:aws:s3:::photos/*"} and a["s3:GetObject"] == {"arn:aws:s3:::photos/*"}
    assert a["s3:ListBucket"] == {"arn:aws:s3:::photos"} and a["s3:ListAllMyBuckets"] == {"*"}
    assert "s3:HeadObject" not in a and "s3:ListObjectsV2" not in a
    assert a["sqs:SendMessage"] == {"arn:aws:sqs:eu-west-1:123456789012:jobs"}  # batch -> the single action
    assert "lambda:InvokeFunction" in a and "states:StartExecution" in a
    assert a["ssm:GetParameter"] == {"arn:aws:ssm:eu-west-1:123456789012:parameter/app/db/host"}
    assert a["secretsmanager:GetSecretValue"] == {"arn:aws:secretsmanager:eu-west-1:123456789012:secret:db/password-*"}
    assert a["logs:PutLogEvents"] == {"arn:aws:logs:eu-west-1:123456789012:log-group:/aws/lambda/x:*"}
    assert "sts:GetCallerIdentity" not in a and policy.skipped == ["sts:GetCallerIdentity"]


def test_document_groups_actions_by_resources():
    doc = ip.build(CALLS).document
    assert doc["Version"] == "2012-10-17"
    statements = doc["Statement"]
    orders = next(s for s in statements if s["Resource"] == "arn:aws:dynamodb:*:*:table/orders")
    assert orders["Action"] == ["dynamodb:GetItem", "dynamodb:Query"]  # PutItem has two tables: its own statement
    both = next(s for s in statements if s["Action"] == "dynamodb:PutItem")
    assert both["Resource"] == ["arn:aws:dynamodb:*:*:table/orders", "arn:aws:dynamodb:*:*:table/users"]
    stars = next(s for s in statements if s["Resource"] == "*")
    assert stars["Action"] == ["dynamodb:ListTables", "s3:ListAllMyBuckets"]
    assert len({s["Sid"] for s in statements}) == len(statements)
    tf = ip.terraform(ip.build(CALLS))
    assert 'data "aws_iam_policy_document" "awsemu"' in tf and '"dynamodb:GetItem", "dynamodb:Query"' in tf


def test_prefixes():
    assert ip.action("stepfunctions", "StartExecution") == "states:StartExecution"
    assert ip.action("cloudwatch", "PutMetricData") == "cloudwatch:PutMetricData"
    assert ip.action("sesv2", "SendEmail") == "ses:SendEmail"
    assert ip.action("dynamodbstreams", "GetRecords") == "dynamodb:GetRecords"


def test_prefix_loads_the_model_once(monkeypatch):
    import botocore.session

    loads = []
    real = botocore.session.get_session
    monkeypatch.setattr(botocore.session, "get_session", lambda: loads.append(1) or real())
    ip.prefix.cache_clear()
    try:
        assert ip.prefix("sqs") == ip.prefix("sqs") == "sqs"
        assert len(loads) == 1
    finally:
        ip.prefix.cache_clear()


def test_command(runner, isolated_home, tmp_path):
    files = px.ProxyFiles(9297)
    files.dir.mkdir(parents=True)
    files.calls.write_text("".join(json.dumps(x) + "\n" for x in CALLS))
    result = runner.invoke(cli, ["iam", "policy", "--service", "dynamodb", "--account", "111122223333"])
    assert result.exit_code == 0, result.output
    doc = json.loads(result.output[: result.output.rindex("}") + 1])
    assert all(
        a.startswith("dynamodb:")
        for s in doc["Statement"]
        for a in (s["Action"] if isinstance(s["Action"], list) else [s["Action"]])
    )
    out = tmp_path / "policy.tf"
    assert runner.invoke(cli, ["iam", "policy", "--format", "terraform", "-o", str(out)]).exit_code == 0
    assert "aws_iam_policy_document" in out.read_text()
    files.calls.write_text(json.dumps(c("sts", "GetCallerIdentity")) + "\n")
    assert runner.invoke(cli, ["iam", "policy"]).exit_code == 1


# ---------------------------------------------------------------- check --iam

from awsemu import iamcheck as ic  # noqa: E402

TF = """
data "aws_iam_policy_document" "app" {
  statement {
    actions   = ["dynamodb:GetItem", "dynamodb:Query", "s3:Get*"]
    resources = ["*"]
  }
  statement {
    effect  = "Deny"
    actions = ["dynamodb:PutItem"]
    resources = ["*"]
  }
}
resource "aws_iam_role_policy" "inline" {
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = ["sqs:SendMessage", "sqs:ReceiveMessage"], Resource = "*" }]
  })
}
resource "aws_iam_role_policy_attachment" "x" {
  policy_arn = "arn:aws:iam::aws:policy/AmazonS3ReadOnlyAccess"
}
"""

SAM = """
Transform: AWS::Serverless-2016-10-31
Resources:
  Fn:
    Type: AWS::Serverless::Function
    Properties:
      Policies:
        - DynamoDBCrudPolicy: {TableName: !Ref Table}
        - AWSLambdaBasicExecutionRole
  Role:
    Type: AWS::IAM::Role
    Properties:
      ManagedPolicyArns: [arn:aws:iam::aws:policy/CloudWatchLogsFullAccess]
      Policies:
        - PolicyName: p
          PolicyDocument:
            Statement:
              - Effect: Allow
                Action: lambda:InvokeFunction
                Resource: !GetAtt Fn.Arn
              - Effect: Deny
                Action: ["s3:DeleteObject"]
                Resource: "*"
"""


def test_granted_from_terraform_sam_and_cdk_out(tmp_path):
    (tmp_path / "main.tf").write_text(TF)
    (tmp_path / "template.yaml").write_text(SAM)
    (tmp_path / "cdk.out").mkdir()
    (tmp_path / "cdk.out" / "App.template.json").write_text(
        json.dumps(
            {
                "Resources": {
                    "P": {
                        "Type": "AWS::IAM::Policy",
                        "Properties": {
                            "PolicyDocument": {
                                "Statement": [{"Effect": "Allow", "Action": ["kinesis:PutRecord"], "Resource": "*"}]
                            }
                        },
                    }
                }
            }
        )
    )
    grants = ic.granted([tmp_path])
    patterns = {g.pattern for g in grants.actions}
    assert {
        "dynamodb:GetItem",
        "dynamodb:Query",
        "s3:Get*",
        "sqs:SendMessage",
        "sqs:ReceiveMessage",
        "lambda:InvokeFunction",
        "kinesis:PutRecord",
    } <= patterns
    assert "dynamodb:PutItem" not in patterns and "s3:DeleteObject" not in patterns  # Deny statements
    policies = {p for p, _ in grants.unexpanded}
    assert {
        "arn:aws:iam::aws:policy/AmazonS3ReadOnlyAccess",
        "DynamoDBCrudPolicy",
        "AWSLambdaBasicExecutionRole",
        "arn:aws:iam::aws:policy/CloudWatchLogsFullAccess",
    } <= policies
    assert grants.files == 3
    assert [g.pattern for g in grants.allows("s3:GetObject")] == ["s3:Get*"]


def test_compare_and_command(runner, isolated_home, tmp_path):
    (tmp_path / "main.tf").write_text(TF)
    needed = ic.needed_from_calls(
        [
            dict(c("dynamodb", "GetItem", "orders"), id=1),
            dict(c("dynamodb", "PutItem", "orders"), id=2),
            dict(c("s3", "HeadObject", "b/k"), id=3),
        ],
        "calls.jsonl",
    )
    result = ic.compare(needed, ic.granted([tmp_path]))
    assert result.missing == ["dynamodb:PutItem"]
    assert {g.pattern for g in result.unused} == {"dynamodb:Query", "sqs:SendMessage", "sqs:ReceiveMessage"}
    assert result.as_dict()["needed"][0]["used_in"] == ["calls.jsonl:1"]

    (tmp_path / "app.py").write_text(
        "import boto3\nddb = boto3.client('dynamodb')\nddb.put_item(TableName='t')\n"
        "ddb.get_item(TableName='t', Key={})\n"
    )
    data = json.loads(runner.invoke(cli, ["check", "--iam", str(tmp_path), "--json"]).output)
    from tests.schema_check import validate

    validate("check-iam", data)
    assert data["missing"] == ["dynamodb:PutItem"]
    assert {n["action"] for n in data["needed"]} == {"dynamodb:GetItem", "dynamodb:PutItem"}
    assert runner.invoke(cli, ["check", "--iam", str(tmp_path), "--strict"]).exit_code == 1
    text = runner.invoke(cli, ["check", "--iam", str(tmp_path)]).output
    assert "missing" in text and "Not expanded" in text and "AmazonS3ReadOnlyAccess" in text


# --- found by mutation testing (mutmut) ---------------------------------------------


def test_resource_arns():
    arn = ip.resource_arn
    assert arn("dynamodb", "dynamodb:ListTables", "orders", "r", "a") == "*"  # listing has no resource
    assert arn("dynamodb", "dynamodb:PutItem", "", "r", "a") == "*"
    assert arn("sns", "sns:Publish", "arn:aws:sns:r:a:t", "r", "a") == "arn:aws:sns:r:a:t"
    assert arn("sns", "sns:Publish", "ARN:x", "r", "a") == "arn:aws:sns:r:a:ARN:x"
    assert arn("dynamodb", "dynamodb:PutItem", "orders", "eu", "1") == "arn:aws:dynamodb:eu:1:table/orders"
    assert arn("s3", "s3:GetObject", "bucket/a/b", "r", "a") == "arn:aws:s3:::bucket/*"
    assert arn("s3", "s3:ListBucket", "bucket/a/b", "r", "a") == "arn:aws:s3:::bucket"
    assert arn("ssm", "ssm:GetParameter", "/a/b", "r", "a") == "arn:aws:ssm:r:a:parameter/a/b"
    assert arn("kms", "kms:Encrypt", "k", "r", "a") == "arn:aws:kms:r:a:key/k"
    assert arn("ecr", "ecr:DescribeImages", "app/web", "r", "a") == "arn:aws:ecr:r:a:repository/app/web"
    assert arn("ecs", "ecs:ListServices", "dev", "r", "a") == "arn:aws:ecs:r:a:cluster/dev"
    assert arn("ecr", "ecr:GetAuthorizationToken", "", "r", "a") == "*"
    assert arn("ecs", "ecs:ListClusters", "", "r", "a") == "*"
    assert arn("glue", "glue:GetDatabase", "db", "r", "a") == "arn:aws:glue:r:a:database/db"
    assert arn("glue", "glue:GetTables", "db", "r", "a") == "arn:aws:glue:r:a:table/db/*"
    assert arn("glue", "glue:BatchCreatePartition", "db", "r", "a") == "arn:aws:glue:r:a:table/db/*"
    assert arn("athena", "athena:StartQueryExecution", "wg", "r", "a") == "arn:aws:athena:r:a:workgroup/wg"
    assert arn("athena", "athena:GetQueryExecution", "", "r", "a") == "*"
    assert arn("acm", "acm:DescribeCertificate", "abc-1", "r", "a") == "arn:aws:acm:r:a:certificate/abc-1"
    assert arn("route53", "route53:GetHostedZone", "Z1", "r", "a") == "arn:aws:route53:::hostedzone/Z1"
    assert arn("cloudwatch", "cloudwatch:SetAlarmState", "hot", "r", "a") == "arn:aws:cloudwatch:r:a:alarm:hot"
    assert arn("cloudwatch", "cloudwatch:DescribeAlarms", "", "r", "a") == "*"
    assert arn("acm", "acm:RequestCertificate", "a.com", "r", "a") == "*"
    assert arn("s3tables", "s3tables:GetTable", "lake", "r", "a") == "arn:aws:s3tables:r:a:bucket/lake"
    assert arn("s3tables", "s3tables:ListTableBuckets", "", "r", "a") == "*"
    assert arn("s3vectors", "s3vectors:PutVectors", "emb", "r", "a") == "arn:aws:s3vectors:r:a:bucket/emb"
    assert arn("s3vectors", "s3vectors:CreateVectorBucket", "emb", "r", "a") == "*"
    assert arn("xray", "xray:GetSamplingRules", "", "r", "a") == "*"
    assert arn("xray", "xray:DeleteSamplingRule", "rule", "r", "a") == "arn:aws:xray:r:a:sampling-rule/rule"
    assert arn("xray", "xray:GetGroup", "web", "r", "a") == "arn:aws:xray:r:a:group/web/*"
    assert arn("events", "events:PutEvents", "bus", "r", "a") == "arn:aws:events:r:a:event-bus/bus"
    assert arn("events", "events:PutRule", "rule", "r", "a") == "arn:aws:events:r:a:rule/rule"
    assert arn("foo", "foo:PutEvents", "x", "r", "a") == "*"
    for op in ("DescribeExecution", "StopExecution", "GetExecutionHistory"):
        assert arn("stepfunctions", f"states:{op}", "e1", "r", "a") == "arn:aws:states:r:a:execution:*"
    assert arn("stepfunctions", "states:StartExecution", "m", "r", "a") == "arn:aws:states:r:a:stateMachine:m"
    assert arn("foo", "foo:StopExecution", "x", "r", "a") == "*"
    assert arn("unknown", "unknown:Do", "x", "r", "a") == "*"


def test_build_counts_skips_and_keeps_going():
    calls = [
        c("sts", "GetCallerIdentity"),
        c("dynamodb", ""),
        c("sqs", "SendMessage", "jobs"),
        c("sns", "Publish", "t"),
        c("dynamodb", "PutItem", "orders"),
        c("dynamodb", "PutItem", "orders"),
    ]
    policy = ip.build(calls, region="eu", account="1")
    assert policy.calls == 4
    assert policy.skipped == ["dynamodb:?", "sts:GetCallerIdentity"]
    assert policy.actions == {
        "sqs:SendMessage": {"arn:aws:sqs:eu:1:jobs"},
        "sns:Publish": {"arn:aws:sns:eu:1:t"},
        "dynamodb:PutItem": {"arn:aws:dynamodb:eu:1:table/orders"},
    }
    only = ip.build(calls, services={"sqs", "dynamodb"})
    assert only.calls == 3 and "sns:Publish" not in only.actions
    assert ip.build([c("sqs", "SendMessage", "jobs")] * 2).calls == 2


def test_build_statements_are_ordered_and_a_star_wins():
    calls = [
        c("sqs", "SendMessage", "zzz"),
        c("sns", "Publish", "aaa"),
        c("dynamodb", "PutItem", "orders"),
        c("dynamodb", "PutItem"),
    ]
    doc = ip.build(calls, region="eu", account="1").document
    assert doc["Version"] == "2012-10-17"
    assert doc["Statement"] == [
        {"Sid": "Awsemu1", "Effect": "Allow", "Action": "dynamodb:PutItem", "Resource": "*"},
        {"Sid": "Awsemu2", "Effect": "Allow", "Action": "sns:Publish", "Resource": "arn:aws:sns:eu:1:aaa"},
        {"Sid": "Awsemu3", "Effect": "Allow", "Action": "sqs:SendMessage", "Resource": "arn:aws:sqs:eu:1:zzz"},
    ]
    same = ip.build([c("sqs", "SendMessage", "q"), c("sqs", "ReceiveMessage", "q")], "eu", "1").document
    assert same["Statement"][0]["Action"] == ["sqs:ReceiveMessage", "sqs:SendMessage"]
    # two groups whose resources sort the other way round than their actions
    calls = [c("sqs", "SendMessage", "a"), c("sns", "Publish", "z")]
    statements = ip.build(calls, "eu", "1").document["Statement"]
    assert [s["Action"] for s in statements] == ["sns:Publish", "sqs:SendMessage"]


def test_terraform_text():
    calls = [c("sqs", "SendMessage", "q"), c("sqs", "ReceiveMessage", "q"), c("dynamodb", "ListTables")]
    policy = ip.build(calls, region="eu", account="1")
    assert ip.terraform(policy, "mine") == (
        'data "aws_iam_policy_document" "mine" {\n'
        "  statement {\n"
        '    sid       = "Awsemu1"\n'
        '    actions   = ["dynamodb:ListTables"]\n'
        '    resources = ["*"]\n'
        "  }\n"
        "  statement {\n"
        '    sid       = "Awsemu2"\n'
        '    actions   = ["sqs:ReceiveMessage", "sqs:SendMessage"]\n'
        '    resources = ["arn:aws:sqs:eu:1:q"]\n'
        "  }\n"
        "}\n"
    )
    document = {
        "Statement": [{"Sid": "S", "Action": ["a:B"], "Resource": ["arn:1", "arn:2"]}],
    }
    assert 'resources = ["arn:1", "arn:2"]' in ip.terraform(ip.Policy(document))


def test_statements_follow_the_first_action_not_the_resource():
    calls = [c("sqs", "ListQueues"), c("dynamodb", "PutItem", "orders")]  # "*" sorts before "arn:..."
    statements = ip.build(calls, "eu", "1").document["Statement"]
    assert [(s["Sid"], s["Action"]) for s in statements] == [
        ("Awsemu1", "dynamodb:PutItem"),
        ("Awsemu2", "sqs:ListQueues"),
    ]
