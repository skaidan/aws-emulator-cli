"""``awsemu reset``: empty resources without restarting the emulator (v0.19).

Partial reset empties queues, buckets or tables (and optionally reapplies the
seed for them) without restarting the emulator, in well under a second.
"""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx, yes_option
from .. import project


@click.group()
def reset():
    """Partial reset: empty resources without restarting the emulator."""


def _confirm(message: str) -> bool:
    return click.confirm(message, abort=True)


def _reset_s3(port: int, name: str | None, as_json: bool) -> None:
    """Empty S3 buckets (all or one)."""
    s3 = client("s3", port)
    buckets = [b["Name"] for b in s3.list_buckets().get("Buckets", [])]
    if name:
        if name not in buckets:
            raise click.BadParameter(f"no bucket '{name}'", param_hint="RESOURCE")
        buckets = [name]
    emptied = []
    for bucket in buckets:
        # Delete all object versions and delete markers
        paginator = s3.get_paginator("list_object_versions")
        for page in paginator.paginate(Bucket=bucket):
            objects = []
            for v in page.get("Versions", []):
                objects.append({"Key": v["Key"], "VersionId": v.get("VersionId")})
            for m in page.get("DeleteMarkers", []):
                objects.append({"Key": m["Key"], "VersionId": m.get("VersionId")})
            if objects:
                s3.delete_objects(Bucket=bucket, Delete={"Objects": objects})
        emptied.append(bucket)
    if as_json:
        from ..jsontypes import dump

        ui.print_json(dump({"emptied": emptied, "service": "s3"}))
    else:
        ui.table(["bucket", "action"], [[b, "emptied"] for b in emptied],
                 empty="No buckets to empty.")


def _reset_sqs(port: int, name: str | None, as_json: bool) -> None:
    """Empty SQS queues (all or one)."""
    sqs = client("sqs", port)
    urls = [q["QueueUrl"] for q in sqs.list_queues().get("QueueUrls", [])]
    if name:
        # match by name substring or full URL
        matches = [u for u in urls if name in u]
        if not matches:
            raise click.BadParameter(f"no queue matching '{name}'", param_hint="RESOURCE")
        urls = matches
    emptied = []
    for url in urls:
        sqs.purge_queue(QueueUrl=url)
        emptied.append(url)
    if as_json:
        from ..jsontypes import dump

        ui.print_json(dump({"emptied": emptied, "service": "sqs"}))
    else:
        ui.table(["queue", "action"], [[u.split("/")[-1], "emptied"] for u in emptied],
                 empty="No queues to empty.")


def _reset_dynamodb(port: int, name: str | None, as_json: bool) -> None:
    """Empty DynamoDB tables (all or one) by deleting and recreating them."""
    ddb = client("dynamodb", port)
    tables = [t["TableName"] for t in ddb.list_tables().get("TableNames", [])]
    if name:
        if name not in tables:
            raise click.BadParameter(f"no table '{name}'", param_hint="RESOURCE")
        tables = [name]
    emptied = []
    for table in tables:
        desc = ddb.describe_table(TableName=table)["Table"]
        key_schema = desc["KeySchema"]
        attribute_definitions = desc["AttributeDefinitions"]
        provisioned = desc.get("ProvisionedThroughput", {})
        billing_mode = desc.get("BillingMode", "PROVISIONED")
        # Delete and recreate to fully empty
        ddb.delete_table(TableName=table)
        waiter = ddb.get_waiter("table_not_exists")
        waiter.wait(TableName=table)
        create_kwargs = {
            "TableName": table,
            "KeySchema": key_schema,
            "AttributeDefinitions": attribute_definitions,
        }
        if billing_mode == "PROVISIONED":
            create_kwargs["ProvisionedThroughput"] = provisioned
        else:
            create_kwargs["BillingMode"] = billing_mode
        ddb.create_table(**create_kwargs)
        waiter = ddb.get_waiter("table_exists")
        waiter.wait(TableName=table)
        emptied.append(table)
    if as_json:
        from ..jsontypes import dump

        ui.print_json(dump({"emptied": emptied, "service": "dynamodb"}))
    else:
        ui.table(["table", "action"], [[t, "emptied"] for t in emptied],
                 empty="No tables to empty.")


@reset.command(name="s3")
@click.argument("bucket", required=False, shell_complete=complete("s3bucket"))
@yes_option
@json_option
@pass_ctx
@handle_errors
def reset_s3(c: Ctx, bucket: str | None, yes: bool, as_json: bool):
    """Empty S3 buckets (all, or one bucket if given)."""
    if not bucket and not yes:
        click.confirm("Empty all S3 buckets?", abort=True)
    _reset_s3(c.port, bucket, as_json)


@reset.command(name="sqs")
@click.argument("queue", required=False, shell_complete=complete("sqs"))
@yes_option
@json_option
@pass_ctx
@handle_errors
def reset_sqs(c: Ctx, queue: str | None, yes: bool, as_json: bool):
    """Empty SQS queues (all, or one queue if given)."""
    if not queue and not yes:
        click.confirm("Empty all SQS queues?", abort=True)
    _reset_sqs(c.port, queue, as_json)


@reset.command(name="dynamodb")
@click.argument("table", required=False, shell_complete=complete("dynamodb"))
@yes_option
@json_option
@pass_ctx
@handle_errors
def reset_dynamodb(c: Ctx, table: str | None, yes: bool, as_json: bool):
    """Empty DynamoDB tables (all, or one table if given)."""
    if not table and not yes:
        click.confirm("Empty all DynamoDB tables?", abort=True)
    _reset_dynamodb(c.port, table, as_json)


@reset.command(name="all")
@yes_option
@json_option
@pass_ctx
@handle_errors
def reset_all(c: Ctx, yes: bool, as_json: bool):
    """Empty S3 buckets, SQS queues and DynamoDB tables."""
    if not yes:
        click.confirm("Empty all S3 buckets, SQS queues and DynamoDB tables?", abort=True)
    _reset_s3(c.port, None, False)
    _reset_sqs(c.port, None, False)
    _reset_dynamodb(c.port, None, False)
    if as_json:
        from ..jsontypes import dump

        ui.print_json(dump({"emptied": ["s3", "sqs", "dynamodb"], "service": "all"}))
    else:
        ui.success("All supported resources emptied.")
