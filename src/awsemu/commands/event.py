"""``awsemu event sample``: print realistic sample events (v0.19).

Use these to test Lambda consumers and event-driven code without waiting for
real events to arrive.
"""

from __future__ import annotations

import json

import click

from ..context import pass_ctx


SAMPLES: dict[str, dict] = {
    "s3-put": {
        "Records": [
            {
                "eventVersion": "2.1",
                "eventSource": "aws:s3",
                "awsRegion": "us-east-1",
                "eventTime": "1970-01-01T00:00:00.000Z",
                "eventName": "ObjectCreated:Put",
                "userIdentity": {"principalId": "AWS:AIDAINPONIXQXHT3IKHL2"},
                "requestParameters": {"sourceIPAddress": "127.0.0.1"},
                "responseElements": {
                    "x-amz-request-id": "EXAMPLE123456789",
                    "x-amz-id-2": "EXAMPLE123/5678abcdefghijklambdaisawesome/mnopqrstuvwxyzABCDEFGH",
                },
                "s3": {
                    "s3SchemaVersion": "1.0",
                    "configurationId": "testConfigRule",
                    "bucket": {
                        "name": "example-bucket",
                        "ownerIdentity": {"principalId": "EXAMPLE"},
                        "arn": "arn:aws:s3:::example-bucket",
                    },
                    "object": {
                        "key": "hello.txt",
                        "size": 1024,
                        "eTag": "d41d8cd98f00b204e9800998ecf8427e",
                        "versionId": "096fKKXTRTUL3on85fQUzl19vfrCsA",
                        "sequencer": "0055AED6DCD90281",
                    },
                },
            }
        ]
    },
    "sqs": {
        "Records": [
            {
                "messageId": "059f36b4-87a3-44ab-83d2-661975830a78",
                "receiptHandle": "AQEBwJnKyrHigUMZj6rY/g5g...",
                "body": "{\"orderId\": \"12345\"}",
                "attributes": {
                    "ApproximateReceiveCount": "1",
                    "SentTimestamp": "1545082649183",
                    "SenderId": "AIDAIENQZJOLO23YVJ4VO",
                    "ApproximateFirstReceiveTimestamp": "1545082649185",
                },
                "messageAttributes": {},
                "md5OfBody": "7b32b8c8...",
                "eventSource": "aws:sqs",
                "eventSourceARN": "arn:aws:sqs:us-east-1:123456789012:my-queue",
                "awsRegion": "us-east-1",
            }
        ]
    },
    "ddb-stream": {
        "Records": [
            {
                "eventID": "1",
                "eventVersion": "1.0",
                "dynamodb": {
                    "Keys": {"id": {"S": "123"}},
                    "NewImage": {"id": {"S": "123"}, "name": {"S": "John"}},
                    "OldImage": {"id": {"S": "123"}, "name": {"S": "Jane"}},
                    "SequenceNumber": "111",
                    "SizeBytes": 26,
                    "StreamViewType": "NEW_AND_OLD_IMAGES",
                },
                "awsRegion": "us-east-1",
                "eventName": "MODIFY",
                "eventSourceARN": "arn:aws:dynamodb:us-east-1:123456789012:table/my-table/stream/2024-01-01T00:00:00.000",
                "eventSource": "aws:dynamodb",
            }
        ]
    },
    "api-gw": {
        "resource": "/{proxy+}",
        "path": "/hello",
        "httpMethod": "GET",
        "requestContext": {
            "resourceId": "123456",
            "apiId": "1234567890",
            "resourcePath": "/{proxy+}",
            "httpMethod": "GET",
            "requestId": "c6af9ac6-7b61-11e6-9a41-93e8deadbeef",
            "accountId": "123456789012",
        },
        "queryStringParameters": {"name": "me"},
        "headers": {"Accept": "text/html"},
        "pathParameters": {"proxy": "hello"},
        "stageVariables": {"stage": "prod"},
    },
    "eventbridge": {
        "version": "0",
        "id": "7bf73129-1428-6cd3-01de-000000000000",
        "detail-type": "EC2 Instance State-change Notification",
        "source": "aws.ec2",
        "account": "123456789012",
        "time": "2024-01-01T00:00:00Z",
        "region": "us-east-1",
        "resources": ["arn:aws:ec2:us-east-1:123456789012:instance/i-1234567890abcdef0"],
        "detail": {"instance-id": "i-1234567890abcdef0", "state": "running"},
    },
    "sns": {
        "Records": [
            {
                "EventVersion": "1.0",
                "EventSubscriptionArn": "arn:aws:sns:us-east-1:123456789012:my-topic:12345",
                "EventSource": "aws:sns",
                "Sns": {
                    "SignatureVersion": "1",
                    "Timestamp": "2024-01-01T00:00:00.000Z",
                    "Signature": "EXAMPLE",
                    "SigningCertUrl": "EXAMPLE",
                    "MessageId": "95df01b4-ee98-5cb9-9903-4df2310c7d80",
                    "Message": "Hello from SNS!",
                    "Subject": "TestInvoke",
                    "Type": "Notification",
                    "UnsubscribeUrl": "EXAMPLE",
                    "TopicArn": "arn:aws:sns:us-east-1:123456789012:my-topic",
                    "MessageAttributes": {},
                },
            }
        ]
    },
    "cognito-trigger": {
        "version": "1",
        "region": "us-east-1",
        "userPoolId": "us-east-1_example",
        "userName": "testuser",
        "callerContext": {
            "awsSdkVersion": "aws-sdk-unknown-unknown",
            "clientId": "1example23456789",
        },
        "triggerSource": "PreSignUp_SignUp",
        "request": {
            "userAttributes": {
                "sub": "example-user-sub",
                "email_verified": "true",
                "cognito:email_aliases": '["test@example.com"]',
                "cognito:user_status": "EXTERNAL_PROVIDER",
                "email": "test@example.com",
                "identities": "[]",
                "cognito:preferred_username": "testuser",
                "cognito:email_alias_verified": "true",
                "cognito:identities_legacy": "[]",
            },
            "validationData": None,
        },
        "response": {
            "autoConfirmUser": False,
            "autoVerifyEmail": False,
            "autoVerifyPhone": False,
            "finalUserStatus": "CONFIRMED",
            "finalPhoneStatus": "UNCONFIRMED",
            "overrideEmail": None,
            "overridePhoneNumber": None,
        },
    },
}


@click.command(name="sample")
@click.argument("event_type", type=click.Choice(sorted(SAMPLES.keys())))
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of pretty-printed.")
@click.option("--set", "overrides", multiple=True, metavar="KEY=VALUE", help="Override fields (key.path=value).")
def event_sample(event_type: str, as_json: bool, overrides: tuple[str, ...]):
    """Print a realistic sample event for Lambda consumers.

    \b
      awsemu event sample s3-put
      awsemu event sample sqs --json
      awsemu event sample ddb-stream --set Records.0.dynamodb.NewImage.name.S=Maria

    Use the output with ``awsemu lambda invoke NAME --event FILE`` or pipe it
    directly into your test code.
    """
    import copy

    event = copy.deepcopy(SAMPLES[event_type])

    for override in overrides:
        key, _, value = override.partition("=")
        if not key or not _:
            raise click.BadParameter(f"'{override}' is not key.path=value", param_hint="--set")
        parts = key.split(".")
        target = event
        for part in parts[:-1]:
            if part not in target:
                target[part] = {}
            target = target[part]
        try:
            target[parts[-1]] = json.loads(value)
        except json.JSONDecodeError:
            target[parts[-1]] = value

    if as_json:
        click.echo(json.dumps(event, indent=2))
    else:
        click.echo(json.dumps(event, indent=2))


@click.group()
def event():
    """Sample events for testing Lambda consumers and event-driven code."""


event.add_command(event_sample, name="sample")
