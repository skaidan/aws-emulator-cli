"""Reading a real account: the read-only guard, and seed import (with fake clients)."""

import io
import pytest

from awsemu import realaccount as ra
from awsemu import seed as seedlib
from awsemu.cli import cli
from tests.test_services import FakeClient

boto3 = pytest.importorskip("boto3")


@pytest.mark.parametrize(
    "op, params, ok",
    [
        ("DescribeTable", {}, True),
        ("ListQueues", {}, True),
        ("GetQueueAttributes", {}, True),
        ("HeadBucket", {}, True),
        ("PutItem", {}, False),
        ("CreateQueue", {}, False),
        ("DeleteTable", {}, False),
        ("GetSecretValue", {}, False),
        ("GetObject", {}, False),
        ("Scan", {}, False),
        ("Query", {}, False),
        ("GetParameters", {"WithDecryption": False}, True),
        ("GetParameters", {"WithDecryption": True}, False),
        ("GetParametersByPath", {}, False),
        ("Decrypt", {}, False),
    ],
)
def test_only_configuration_reads(op, params, ok):
    assert ra.allowed(op, params) is ok


def test_session_is_guarded_and_uses_the_profile(profile):
    sess = ra.session(profile)
    assert sess.region_name == "eu-west-1"
    assert sess.get_credentials().access_key == "AKIDEV"  # not the environment's
    sqs = ra.client(sess, "sqs")
    assert sqs.meta.endpoint_url.startswith("https://sqs.eu-west-1.amazonaws.com")  # not AWS_ENDPOINT_URL
    with pytest.raises(ra.NotReadOnly, match="refusing sqs:CreateQueue"):
        sqs.create_queue(QueueName="x")  # refused before anything is sent
    with pytest.raises(ra.NotReadOnly):
        ra.client(sess, "secretsmanager").get_secret_value(SecretId="db")
    with pytest.raises(ra.NotReadOnly):
        ra.session("")


def test_localize_rewrites_only_this_account():
    definition = {
        "States": {
            "A": {"Resource": "arn:aws:lambda:eu-west-1:123456789012:function:f"},
            "B": {"Resource": "arn:aws:states:::sqs:sendMessage"},
            "C": {"Resource": "arn:aws:sns:eu-west-1:999999999999:other"},
        }
    }
    out = ra.localize(definition, "123456789012")
    assert out["States"]["A"]["Resource"] == "arn:aws:lambda:us-east-1:000000000000:function:f"
    assert out["States"]["B"]["Resource"] == "arn:aws:states:::sqs:sendMessage"
    assert out["States"]["C"]["Resource"] == "arn:aws:sns:us-east-1:999999999999:other"


class FakeSession:
    region_name = "eu-west-1"

    def __init__(self, clients):
        self.clients = clients

    def client(self, service, config=None):
        return self.clients[service]


def test_import_reads_configuration_not_data():
    def location(Bucket):
        return {"LocationConstraint": "eu-west-1" if Bucket == "here" else "us-west-2"}

    clients = {
        "sts": FakeClient(get_caller_identity={"Account": "123456789012"}),
        "s3": FakeClient(list_buckets={"Buckets": [{"Name": "here"}, {"Name": "there"}]}, get_bucket_location=location),
        "sqs": FakeClient(
            list_queues=[{"QueueUrls": ["https://sqs/123/jobs", "https://sqs/123/jobs-dlq"]}],
            get_queue_attributes=lambda QueueUrl, AttributeNames: {
                "Attributes": (
                    {
                        "RedrivePolicy": '{"deadLetterTargetArn": "arn:aws:sqs:eu-west-1:123:jobs-dlq", '
                        '"maxReceiveCount": 3}',
                        "VisibilityTimeout": "60",
                    }
                    if QueueUrl.endswith("/jobs")
                    else {}
                )
            },
        ),
        "dynamodb": FakeClient(
            list_tables=[{"TableNames": ["orders"]}],
            describe_table={
                "Table": {
                    "AttributeDefinitions": [
                        {"AttributeName": "id", "AttributeType": "S"},
                        {"AttributeName": "n", "AttributeType": "N"},
                    ],
                    "KeySchema": [
                        {"AttributeName": "id", "KeyType": "HASH"},
                        {"AttributeName": "n", "KeyType": "RANGE"},
                    ],
                }
            },
        ),
        "sns": FakeClient(
            list_topics=[{"Topics": [{"TopicArn": "arn:aws:sns:eu-west-1:123:events"}]}],
            list_subscriptions_by_topic=[
                {
                    "Subscriptions": [
                        {"Protocol": "sqs", "Endpoint": "arn:aws:sqs:eu-west-1:123:jobs", "SubscriptionArn": "s1"},
                        {"Protocol": "email", "Endpoint": "a@b.c", "SubscriptionArn": "s2"},
                    ]
                }
            ],
            get_subscription_attributes={"Attributes": {"RawMessageDelivery": "true"}},
        ),
        "secretsmanager": FakeClient(list_secrets=[{"SecretList": [{"Name": "db/password"}]}]),
        "ssm": FakeClient(
            describe_parameters=[
                {"Parameters": [{"Name": "/app/host", "Type": "String"}, {"Name": "/app/key", "Type": "SecureString"}]}
            ],
            get_parameters={"Parameters": [{"Name": "/app/host", "Type": "String", "Value": "db"}]},
        ),
        "kinesis": FakeClient(list_streams=[{"StreamNames": []}]),
        "stepfunctions": FakeClient(list_state_machines=[{"stateMachines": []}]),
        "events": FakeClient(
            list_rules=[{"Rules": [{"Name": "nightly", "ScheduleExpression": "rate(1 day)"}]}],
            list_targets_by_rule=[
                {
                    "Targets": [
                        {"Arn": "arn:aws:sqs:eu-west-1:123:jobs", "Input": '{"run": 1}'},
                        {"Arn": "arn:aws:sqs:eu-west-1:123:elsewhere"},
                    ]
                }
            ],
        ),
        "scheduler": FakeClient(list_schedules=[{"Schedules": []}]),
        "pipes": FakeClient(list_pipes=[{"Pipes": []}]),
        "appconfig": FakeClient(
            list_applications=[{"Items": [{"Id": "a1", "Name": "shop"}]}],
            list_environments=[{"Items": [{"Name": "prod"}]}],
            list_configuration_profiles=[
                {
                    "Items": [
                        {"Id": "p1", "Name": "flags", "LocationUri": "hosted", "Type": "AWS.Freeform"},
                        {"Id": "p2", "Name": "remote", "LocationUri": "s3://b/k", "Type": "AWS.Freeform"},
                    ]
                }
            ],
            list_hosted_configuration_versions=[{"Items": [{"VersionNumber": 1}]}],
            get_hosted_configuration_version={"Content": io.BytesIO(b'{"a": 1}'), "ContentType": "application/json"},
        ),
        "firehose": FakeClient(
            list_delivery_streams={"DeliveryStreamNames": ["clicks", "elsewhere"], "HasMoreDeliveryStreams": False},
            describe_delivery_stream=lambda DeliveryStreamName: {
                "DeliveryStreamDescription": {
                    "DeliveryStreamName": DeliveryStreamName,
                    "DeliveryStreamStatus": "ACTIVE",
                    "DeliveryStreamType": "DirectPut",
                    "Destinations": [
                        {
                            "DestinationId": "d1",
                            "ExtendedS3DestinationDescription": {
                                "RoleARN": "arn:aws:iam::123:role/theirs",
                                "BucketARN": "arn:aws:s3:::" + ("here" if DeliveryStreamName == "clicks" else "far"),
                                "Prefix": "c/",
                                "BufferingHints": {"SizeInMBs": 5, "IntervalInSeconds": 300},
                                "CompressionFormat": "GZIP",
                            },
                        }
                    ],
                }
            },
        ),
        "ses": FakeClient(list_identities=[{"Identities": ["a@example.com"]}]),
        "glue": FakeClient(
            get_databases=[{"DatabaseList": [{"Name": "sales", "Description": "Sales"}]}],
            get_tables=[
                {
                    "TableList": [
                        {
                            "Name": "orders",
                            "StorageDescriptor": {
                                "Columns": [{"Name": "id", "Type": "int"}],
                                "Location": "s3://lake/orders/",
                                "SerdeInfo": {"SerializationLibrary": "org.openx.data.jsonserde.JsonSerDe"},
                            },
                        },
                        {"Name": "view", "TableType": "VIRTUAL_VIEW"},
                    ]
                }
            ],
        ),
        "ecr": FakeClient(
            describe_repositories=[
                {
                    "repositories": [
                        {
                            "repositoryName": "app/web",
                            "imageTagMutability": "IMMUTABLE",
                            "imageScanningConfiguration": {"scanOnPush": True},
                        }
                    ]
                }
            ],
            get_lifecycle_policy={"lifecyclePolicyText": '{"rules": []}'},
        ),
        "acm": FakeClient(
            list_certificates=[
                {
                    "CertificateSummaryList": [
                        {
                            "CertificateArn": "arn:aws:acm:eu-west-1:123:certificate/1",
                            "DomainName": "a.com",
                            "Type": "AMAZON_ISSUED",
                        },
                        {
                            "CertificateArn": "arn:aws:acm:eu-west-1:123:certificate/2",
                            "DomainName": "b.com",
                            "Type": "IMPORTED",
                        },
                    ]
                }
            ]
        ),
        "route53": FakeClient(
            list_hosted_zones=[
                {"HostedZones": [{"Id": "/hostedzone/Z1", "Name": "a.com.", "Config": {"PrivateZone": False}}]}
            ],
            list_resource_record_sets=[
                {
                    "ResourceRecordSets": [
                        {"Name": "a.com.", "Type": "NS", "TTL": 172800, "ResourceRecords": [{"Value": "ns-1."}]},
                        {"Name": "w.a.com.", "Type": "A", "TTL": 60, "ResourceRecords": [{"Value": "1.2.3.4"}]},
                    ]
                }
            ],
        ),
        "cloudwatch": FakeClient(
            describe_alarms=[
                {
                    "MetricAlarms": [
                        {
                            "AlarmName": "slow",
                            "Namespace": "Shop",
                            "MetricName": "Latency",
                            "Statistic": "Sum",
                            "Period": 300,
                            "Threshold": 5.0,
                            "ComparisonOperator": "LessThanThreshold",
                            "EvaluationPeriods": 2,
                            "AlarmActions": ["arn:aws:sns:eu-west-1:123:events", "arn:aws:sns:eu-west-1:123:theirs"],
                        }
                    ],
                    "CompositeAlarms": [{"AlarmName": "c"}],
                }
            ]
        ),
        "xray": FakeClient(
            get_sampling_rules=[
                {
                    "SamplingRuleRecords": [
                        {
                            "SamplingRule": {
                                "RuleName": "Default",
                                "Priority": 10000,
                                "FixedRate": 0.05,
                                "ReservoirSize": 1,
                            }
                        },
                        {
                            "SamplingRule": {
                                "RuleName": "checkout",
                                "Priority": 100,
                                "FixedRate": 0.5,
                                "ReservoirSize": 2,
                                "ServiceName": "shop",
                                "Host": "*",
                                "Attributes": {},
                            }
                        },
                    ]
                }
            ]
        ),
        "s3tables": FakeClient(
            list_table_buckets=[
                {
                    "tableBuckets": [
                        {"arn": "arn:aws:s3tables:eu-west-1:123:bucket/lake", "name": "lake", "type": "customer"},
                        {"arn": "arn:aws:s3tables:eu-west-1:123:bucket/aws-s3", "name": "aws-s3", "type": "aws"},
                    ]
                }
            ],
            list_namespaces=[{"namespaces": [{"namespace": ["sales"]}]}],
            list_tables=[{"tables": [{"namespace": ["sales"], "name": "orders"}]}],
        ),
        "s3vectors": FakeClient(
            list_vector_buckets=[{"vectorBuckets": [{"vectorBucketName": "embeddings"}]}],
            list_indexes=[{"indexes": [{"indexName": "docs"}]}],
            get_index={
                "index": {"indexName": "docs", "dimension": 8, "distanceMetric": "euclidean", "dataType": "float32"}
            },
        ),
        "kms": FakeClient(
            list_keys=[{"Keys": [{"KeyId": "k1"}, {"KeyId": "k2"}]}],
            list_aliases=[
                {"Aliases": [{"AliasName": "alias/app", "TargetKeyId": "k1"}, {"AliasName": "alias/aws/s3"}]}
            ],
            describe_key=lambda KeyId: {
                "KeyMetadata": {"KeyId": KeyId, "KeyManager": "CUSTOMER", "KeyState": "Enabled", "Description": "d"}
            },
            get_key_policy={"Policy": '{"Statement": [{"Sid": "Enable IAM User Permissions"}]}'},
        ),
    }
    data, notes = ra.import_seed(FakeSession(clients), set(seedlib.SECTIONS))
    assert data["buckets"] == [{"name": "here"}]
    assert data["queues"][0] == {"name": "jobs", "visibility_timeout": 60, "dlq": "jobs-dlq", "max_receive": 3}
    assert data["tables"] == [{"name": "orders", "pk": "id", "sk": "n:N"}]
    assert data["topics"] == [{"name": "events", "subscriptions": [{"sqs": "jobs", "raw": True}]}]
    assert data["secrets"] == [{"name": "db/password", "value": ra.PLACEHOLDER}]
    assert {"name": "/app/key", "value": ra.PLACEHOLDER, "type": "SecureString"} in data["parameters"]
    assert {"name": "/app/host", "value": "db"} in data["parameters"]
    assert data["rules"] == [
        {"name": "nightly", "schedule": "rate(1 day)", "targets": [{"sqs": "jobs", "input": {"run": 1}}]}
    ]
    assert any("left out target sqs:elsewhere" in n for n in notes)
    assert data["kms_keys"] == [{"aliases": ["alias/app"], "description": "d"}]
    assert data["appconfig"] == [
        {"name": "shop", "environments": ["prod"], "profiles": [{"name": "flags", "content": {"a": 1}}]}
    ]
    assert any("1 AppConfig profile(s) copied with their content" in n for n in notes)
    assert any("shop/remote" in n for n in notes)
    assert data["delivery_streams"] == [
        {"name": "clicks", "s3": {"bucket": "here", "prefix": "c/", "compression": "GZIP"}}
    ]
    assert any("delivery stream elsewhere: left out" in n for n in notes)
    assert data["email_identities"] == [{"name": "a@example.com"}]
    assert data["sampling_rules"] == [
        {"name": "checkout", "priority": 100, "fixed_rate": 0.5, "reservoir_size": 2, "service_name": "shop"}
    ]
    assert data["table_buckets"] == [
        {"name": "lake", "namespaces": [{"name": "sales", "tables": [{"name": "orders"}]}]}
    ]
    assert data["vector_buckets"] == [
        {
            "name": "embeddings",
            "indexes": [{"name": "docs", "dimension": 8, "distance": "euclidean", "data_type": "float32"}],
        }
    ]
    assert data["repositories"] == [
        {"name": "app/web", "scan_on_push": True, "tag_mutability": "IMMUTABLE", "lifecycle_policy": {"rules": []}}
    ]
    assert any("1 ECR repositories" in n for n in notes)
    assert data["certificates"] == [{"domain": "a.com"}]
    assert any("1 imported ACM certificates left out" in n for n in notes)
    assert data["hosted_zones"] == [
        {"name": "a.com", "records": [{"name": "w.a.com", "type": "A", "ttl": 60, "values": ["1.2.3.4"]}]}
    ]
    assert data["alarms"][0]["actions"] == [{"topic": "events"}] and data["alarms"][0]["statistic"] == "Sum"
    assert any("alarm slow: left out action" in n for n in notes) and any(
        "1 CloudWatch alarms left out" in n for n in notes
    )
    assert data["glue_databases"] == [
        {
            "name": "sales",
            "description": "Sales",
            "tables": [{"name": "orders", "location": "s3://lake/orders/", "format": "json", "columns": {"id": "int"}}],
        }
    ]
    assert any("skipped Glue table sales.view" in n for n in notes)
    assert any("1 KMS key(s)" in n for n in notes) and any("without an alias" in n for n in notes)
    ops = [op for c in clients.values() for op, _ in c.calls]
    assert "get_secret_value" not in ops and "scan" not in ops and "get_object" not in ops
    assert not {"decrypt", "generate_data_key", "create_key", "get_public_key"} & set(ops)
    assert dict(clients["ssm"].calls)["get_parameters"]["WithDecryption"] is False
    assert any("email" in n for n in notes) and any("functions" in n for n in notes)
    seedlib.load_text(seedlib.dump(data))  # a valid seed


def test_command_needs_a_profile_and_asks(runner):
    assert runner.invoke(cli, ["seed", "import"]).exit_code == 2
