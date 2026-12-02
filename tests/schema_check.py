"""Validate a --json output against its published schema (awsemu.schemas)."""

import pytest

from awsemu import schemas


def validate(name: str, data) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(data, {"$schema": schemas.DRAFT, **schemas.SCHEMAS[name]})


def schema_for(args: tuple) -> str | None:
    """The schema of ``awsemu ARGS --json``, from the command line."""
    words = [a for a in args if not a.startswith("-") and not a.isdigit()]
    flags = set(args)
    key = " ".join(words[:2])
    if words[:1] == ["status"]:
        return "status-all" if "--all" in flags else "status"
    if words[:2] == ["fidelity", "run"]:
        return "fidelity-run"
    if words[:1] == ["fidelity"]:
        return "fidelity-compare" if "--compare" in flags else "fidelity"
    if words[:1] == ["check"]:
        return "check-iam" if "--iam" in flags else "check"
    if words[:1] == ["install"]:
        return "install-list"
    return {
        "overview": "overview",
        "doctor": "doctor",
        "explain": "explain",
        "proxy calls": "proxy-calls",
        "proxy status": "proxy-status",
        "proxy faults": "proxy-faults",
        "proxy shadow": "proxy-shadow",
        "proxy cost": "proxy-cost",
        "snapshot ls": "snapshot-ls",
        "config explain": "config-explain",
        "sqs ls": "sqs-ls",
        "sns ls": "sns-ls",
        "ddb ls": "ddb-ls",
        "dynamodb ls": "ddb-ls",
        "api ls": "api-ls",
        "api routes": "api-routes",
        "api invoke": "api-invoke",
        "cognito ls": "cognito-ls",
        "cognito users": "cognito-users",
        "cognito token": "cognito-token",
        "cognito pool": "cognito-pool-create",
        "kms ls": "kms-ls",
        "appconfig ls": "appconfig-ls",
        "appconfig get": "appconfig-get",
        "firehose ls": "firehose-ls",
        "firehose put": "firehose-put",
        "ecr ls": "ecr-ls",
        "ecs ls": "ecs-ls",
        "glue ls": "glue-ls",
        "athena query": "athena-query",
        "stack ls": "stack-ls",
        "stack events": "stack-events-line",
        "stack outputs": "stack-outputs",
        "stack deploy": "stack-deploy",
        "ses identities": "ses-identities",
        "ses sent": "ses-sent",
        "events schedules": "events-schedules",
        "events pipes": "events-pipes",
        "issues": "issues",
    }.get(key) or {"overview": "overview", "doctor": "doctor", "explain": "explain", "issues": "issues"}.get(
        words[0] if words else ""
    )
