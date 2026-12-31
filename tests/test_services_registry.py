"""The service registry: every service implements every hook, or says why not."""

from __future__ import annotations

import pkgutil

import pytest

import awsemu.services as services_pkg
from awsemu.services import HOOKS, ORDER, all_services, get

SERVICES = all_services()


def test_every_module_is_registered_once():
    modules = {m.name for m in pkgutil.iter_modules(services_pkg.__path__)}
    # fake_data is a utility module, not a service
    modules.discard("fake_data")
    assert modules == set(ORDER)
    names = [s.name for s in SERVICES]
    assert len(names) == len(set(names))
    assert len({s.alias for s in SERVICES}) == len(SERVICES)


@pytest.mark.parametrize("service", SERVICES, ids=lambda s: s.name)
def test_each_hook_is_there_or_explained(service):
    for hook in HOOKS:
        value = getattr(service, hook)
        present = bool(value) if hook == "completions" else value is not None
        if present:
            assert hook not in service.missing, f"{service.name}.{hook} exists but is listed as missing"
        else:
            assert service.missing.get(hook), f"{service.name} has no '{hook}' and doesn't say why (missing=...)"
    assert set(service.missing) <= set(HOOKS)


def test_lookup_by_any_name():
    assert get("stepfunctions") is get("sfn") is get("states")
    assert get("secrets").name == "secretsmanager"
    with pytest.raises(KeyError):
        get("nonexistent-service")


def test_the_commands_see_what_they_saw_before_the_registry():
    from awsemu.browse import DETAILS
    from awsemu.commands.describe import HANDLERS
    from awsemu.commands.overview import SERVICES as OVERVIEW
    from awsemu.commands.watch import COLLECTORS
    from awsemu.completion import _listers

    # Common services by their registry name (name field)
    common = [
        "s3",
        "sqs",
        "dynamodb",
        "sns",
        "lambda",
        "secretsmanager",
        "kms",
        "ses",
        "appconfig",
        "ssm",
        "kinesis",
        "firehose",
        "events",
        "scheduler",
        "pipes",
        "stepfunctions",
    ]
    overview_names = [s[1] for s in OVERVIEW]
    details_names = list(DETAILS)
    collectors_names = list(COLLECTORS)
    handlers_names = set(HANDLERS)

    # All common services must be present in OVERVIEW, DETAILS, HANDLERS (by name)
    # Note: HANDLERS uses names, not aliases (except for some specific ones)
    common_aliases = {
        "s3": "s3",
        "sqs": "sqs",
        "dynamodb": "dynamodb",
        "sns": "sns",
        "lambda": "lambda",
        "secretsmanager": "secretsmanager",
        "kms": "kms",
        "ses": "ses",
        "appconfig": "appconfig",
        "ssm": "ssm",
        "kinesis": "kinesis",
        "firehose": "firehose",
        "events": "events",
        "scheduler": "scheduler",
        "pipes": "pipes",
        "stepfunctions": "states",
    }
    for name, alias in common_aliases.items():
        assert name in overview_names, f"Missing {name} in OVERVIEW"
        assert name in details_names, f"Missing {name} in DETAILS"
        assert alias in handlers_names, f"Missing {alias} in HANDLERS for {name}"

    # COLLECTORS uses service aliases, not names
    common_aliases_list = [
        "s3", "sqs", "dynamodb", "sns", "lambda", "secrets", "kms", "ses",
        "appconfig", "ssm", "kinesis", "firehose", "eventbridge-v2", "schedules",
        "pipes", "sfn",
    ]
    for alias in common_aliases_list:
        assert alias in collectors_names, f"Missing {alias} in COLLECTORS"

    # Core services that should always be present (by name)
    core_services = [
        "logs", "iam", "apigateway", "cognito-idp", "cloudformation",
        "ecr", "ecs", "glue", "athena", "rds", "elasticache",
        "acm", "route53", "cloudwatch", "xray", "s3tables", "s3vectors",
    ]
    for name in core_services:
        assert name in overview_names, f"Missing {name} in OVERVIEW"
        assert name in details_names, f"Missing {name} in DETAILS"
        assert name in handlers_names, f"Missing {name} in HANDLERS"

    # COLLECTORS specific aliases
    assert "sfn" in collectors_names
    assert "stacks" in collectors_names

    # HANDLERS specific
    assert "states" in handlers_names

    # _listers minimum keys
    listers_keys = set(_listers())
    assert listers_keys >= {
        "s3path", "queue", "table", "topic", "function", "log-group",
        "secret", "parameter", "stream", "event-bus", "statemachine",
        "api", "userpool", "kms-key", "ses-identity", "delivery-stream",
        "appconfig-app", "schedule", "pipe", "stack", "repository",
        "cluster", "glue-database", "workgroup", "db-instance",
        "cache-cluster", "certificate", "hosted-zone", "alarm",
        "xray-group", "sampling-rule", "table-bucket", "vector-bucket",
    }


def test_every_seed_section_has_one_service():
    from awsemu import seed as seedlib
    from awsemu.seeding import APPLY_ORDER
    from awsemu.services import seed_sections

    sections_dict = seed_sections()
    
    # APPLY_ORDER must match SECTIONS
    assert sorted(seedlib.SECTIONS) == sorted(APPLY_ORDER)

    # Every service with a seed_section must be in the registry
    services_with_seed = [s for s in SERVICES if s.seed_section]
    for s in services_with_seed:
        assert s.seed_section in sections_dict, f"Service {s.name} has seed_section {s.seed_section} not in registry"

    # No duplicate seed_sections in registry
    assert len(sections_dict) == len(set(sections_dict.keys()))


@pytest.mark.parametrize("service", SERVICES, ids=lambda s: s.name)
def test_iam_policy_knows_each_services_arns(service):
    # IAM tables stay in iampolicy.py (they also cover services outside the registry);
    # this keeps a new service from silently getting Resource "*" in `awsemu iam policy`.
    from awsemu.iampolicy import resource_arn

    arn = resource_arn(service.name, f"{service.arn}:SomeAction", "name", "us-east-1", "123456789012")
    assert arn.startswith(f"arn:aws:{service.arn}:"), f"add {service.name} to iampolicy.resource_arn's templates"
