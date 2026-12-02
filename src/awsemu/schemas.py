"""JSON Schemas (draft 2020-12) of awsemu's ``--json`` outputs.

The source of truth: ``scripts/gen_schemas.py`` writes them to ``docs/schemas/`` and the
contract tests (``tests/test_json_contract.py``) validate real outputs against them, so a
schema can't drift from what the command prints. Objects allow extra fields: adding a
field isn't a breaking change (docs/scripting.md); removing or renaming one is.

Where an output is built from a typed result class (:mod:`awsemu.jsontypes` ``dump``), its
schema comes from the type (:func:`from_type`), so a field added to the type is in the schema
too; only the outputs that are raw AWS shapes or that no class describes yet are written here.

``COMMANDS`` maps each schema to the command that prints it.
"""

from __future__ import annotations

import dataclasses
import types
import typing
from typing import Any

DRAFT = "https://json-schema.org/draft/2020-12/schema"

S: dict[str, Any] = {"type": "string"}
S_NULL: dict[str, Any] = {"type": ["string", "null"]}
INT: dict[str, Any] = {"type": "integer"}
INT_NULL: dict[str, Any] = {"type": ["integer", "null"]}
N: dict[str, Any] = {"type": "number"}
N_NULL: dict[str, Any] = {"type": ["number", "null"]}
B: dict[str, Any] = {"type": "boolean"}
B_NULL: dict[str, Any] = {"type": ["boolean", "null"]}
STRINGS: dict[str, Any] = {"type": "array", "items": S}
AWS_OBJECTS: dict[str, Any] = {"type": "array", "items": {"type": "object"}}


def obj(required: dict[str, Any], optional: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    """An object with these fields (all required, plus optional ones); extra fields allowed."""
    return {"type": "object", "required": sorted(required), "properties": {**required, **(optional or {})}, **extra}


def array(items: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": items}


def from_type(tp: Any) -> dict[str, Any]:
    """The schema of a type: dataclasses (every field required, except OPTIONAL ones, which are
    left out when unset: see :func:`awsemu.jsontypes.dump`),
    ``str``/``int``/``float``/``bool``, ``X | None``, ``Literal``, ``list[X]`` and ``dict[str, X]``."""
    if dataclasses.is_dataclass(tp) and isinstance(tp, type):
        hints = typing.get_type_hints(tp)
        required, optional = {}, {}
        for f in dataclasses.fields(tp):
            if f.metadata.get("optional"):  # absent when unset, never null
                bare = [a for a in typing.get_args(hints[f.name]) if a is not type(None)]
                optional[f.name] = from_type(bare[0] if len(bare) == 1 else hints[f.name])
            else:
                required[f.name] = from_type(hints[f.name])
        return obj(required, optional)
    origin, args = typing.get_origin(tp), typing.get_args(tp)
    if origin is typing.Literal:
        return {"enum": list(args)}
    if origin in (typing.Union, types.UnionType) and type(None) in args and len(args) == 2:
        inner = from_type(next(a for a in args if a is not type(None)))
        if set(inner) == {"type"} and isinstance(inner["type"], str):
            return {"type": [inner["type"], "null"]}
        if set(inner) == {"enum"}:
            return {"enum": [*inner["enum"], None]}
        return {"oneOf": [{"type": "null"}, inner]}
    if origin is list and args:
        return array(from_type(args[0]))
    if origin is dict and args:
        return {"type": "object", "additionalProperties": from_type(args[1])}
    if tp is Any:
        return {}  # any JSON value
    simple = {str: S, int: INT, float: N, bool: B}
    if tp in simple:
        return dict(simple[tp])
    raise TypeError(f"no JSON Schema for {tp!r}: write it by hand in awsemu.schemas")


def _instance() -> dict[str, Any]:
    from .runtime import Instance

    return from_type(Instance)


def _diagnosis_check() -> type:
    from .diagnosis import Check

    return Check


def _config_value() -> type:
    from .config import Value

    return Value


def _versions() -> type:
    from .install import Versions

    return Versions


def _check_report() -> type:
    from .check import ReportOut

    return ReportOut


def _difference() -> type:
    from .check import DifferenceOut

    return DifferenceOut


def _call_record() -> type:
    from .awscalls import CallRecord

    return CallRecord


def _cost_estimate() -> type:
    from .cost import CostEstimate

    return CostEstimate


def _run_report() -> type:
    from .fidelityrun import RunReport

    return RunReport


def _log_group() -> type:
    from .services.logs import LogGroupOut

    return LogGroupOut


def _log_line() -> type:
    from .services.logs import LogLine

    return LogLine


def _api_out() -> type:
    from .services.apigateway import ApiOut

    return ApiOut


def _api_route() -> type:
    from .services.apigateway import Route

    return Route


def _api_invoke() -> type:
    from .services.apigateway import InvokeOut

    return InvokeOut


def _cognito_pool() -> type:
    from .services.cognito import PoolOut

    return PoolOut


def _cognito_created() -> type:
    from .services.cognito import CreatedOut

    return CreatedOut


def _cognito_user() -> type:
    from .services.cognito import UserOut

    return UserOut


def _cognito_credentials() -> type:
    from .services.cognito import CredentialsOut

    return CredentialsOut


def _cognito_token() -> type:
    from .services.cognito import TokenOut

    return TokenOut


def _kms_key() -> type:
    from .services.kms import KeyOut

    return KeyOut


def _appconfig_app() -> type:
    from .services.appconfig import AppOut

    return AppOut


def _appconfig_get() -> type:
    from .services.appconfig import ConfigOut

    return ConfigOut


def _firehose_stream() -> type:
    from .services.firehose import StreamOut

    return StreamOut


def _firehose_put() -> type:
    from .services.firehose import PutOut

    return PutOut


def _ecr_repository() -> type:
    from .services.ecr import RepositoryOut

    return RepositoryOut


def _ecs_cluster() -> type:
    from .services.ecs import ClusterOut

    return ClusterOut


def _glue_table() -> type:
    from .services.glue import TableOut

    return TableOut


def _athena_query() -> type:
    from .services.athena import QueryOut

    return QueryOut


def _stack_out() -> type:
    from .services.cloudformation import StackOut

    return StackOut


def _stack_event() -> type:
    from .services.cloudformation import EventOut

    return EventOut


def _stack_output() -> type:
    from .services.cloudformation import OutputOut

    return OutputOut


def _stack_deploy() -> type:
    from .services.cloudformation import DeployOut

    return DeployOut


def _ses_identity() -> type:
    from .services.ses import IdentityOut

    return IdentityOut


def _ses_sent() -> type:
    from .services.ses import SentOut

    return SentOut


def _schedule() -> type:
    from .services.scheduler import ScheduleOut

    return ScheduleOut


def _pipe() -> type:
    from .services.pipes import PipeOut

    return PipeOut


def _issue_out() -> type:
    from .issues import IssueOut

    return IssueOut


def _saved_snapshot() -> type:
    from .seeding import SavedSnapshot

    return SavedSnapshot


STATUS = _instance()

CALL = from_type(_call_record())
DIFFERENCE = from_type(_difference())

SCHEMAS: dict[str, dict[str, Any]] = {
    "status": STATUS,
    "status-all": array(STATUS),
    "overview": {
        "type": "object",
        "additionalProperties": obj({"label": S, "items": STRINGS, "error": S_NULL}),
    },
    "doctor": obj(
        {
            "ok": B,
            "problems": INT,
            "checks": array(from_type(_diagnosis_check())),
        }
    ),
    "fidelity": obj(
        {
            "release": S,
            "commit": S_NULL,
            "scored_at": S_NULL,
            "installed": S_NULL,
            "services": {
                "type": "object",
                "additionalProperties": obj(
                    {"passed": INT, "total": INT, "multi_service_passed": INT, "multi_service_total": INT},
                    {"failures": array(obj({"test": S, "operation": S, "mismatch": S, "expected": S, "actual": S}))},
                ),
            },
        }
    ),
    "fidelity-compare": obj(
        {
            "from": obj({"release": S, "suite": S_NULL}),
            "to": obj({"release": S, "suite": S_NULL}),
            "services": {
                "type": "object",
                "additionalProperties": obj(
                    {
                        "from": obj({"passed": INT, "total": INT}),
                        "to": obj({"passed": INT, "total": INT}),
                        "fixed": STRINGS,
                        "regressed": STRINGS,
                        "added_passing": STRINGS,
                        "added_failing": STRINGS,
                        "removed": STRINGS,
                    }
                ),
            },
        }
    ),
    "fidelity-run": from_type(_run_report()),
    "check": from_type(_check_report()),
    "check-iam": obj(
        {
            "needed": array(obj({"action": S, "used_in": STRINGS, "granted_by": STRINGS})),
            "missing": STRINGS,
            "unused_grants": array(obj({"action": S, "file": S, "line": INT})),
            "not_expanded": array(obj({"policy": S, "file": S})),
            "policy_files": INT,
        }
    ),
    "explain": obj(
        {
            "call": {"type": "object"},
            "release": S,
            "fidelity_tests": S,
            "operation": S_NULL,
            "tests": INT,
            "passed": INT,
            "differences": array(DIFFERENCE),
            "matching": STRINGS,
            "verdict": {
                "enum": [
                    "injected",
                    "known_difference",
                    "possible_difference",
                    "emulator_gap",
                    "likely_your_code",
                    "unknown",
                    "succeeded",
                ]
            },
            "advice": S,
        }
    ),
    "proxy-calls": array(CALL),
    "proxy-status": {
        "oneOf": [
            obj(
                {
                    "running": {"const": True},
                    "emulator_port": INT,
                    "port": INT,
                    "endpoint_url": S,
                    "pid": INT,
                    "ca": S_NULL,
                    "calls": INT,
                    "faults": STRINGS,
                    "calls_file": S,
                }
            ),
            obj({"running": {"const": False}, "emulator_port": INT}),
        ]
    },
    "proxy-faults": array(obj({"rule": S, "hits": INT, "active": B, "remaining_s": N_NULL})),
    "proxy-shadow": obj({"compared": INT, "differ": INT, "failed": INT, "calls": AWS_OBJECTS}),
    "proxy-cost": from_type(_cost_estimate()),
    "issues": array(from_type(_issue_out())),
    "install-list": from_type(_versions()),
    "config-explain": array(from_type(_config_value())),
    "snapshot-ls": array(from_type(_saved_snapshot())),
    "sqs-ls": array(obj({"name": S, "url": S, "visible": INT_NULL, "in_flight": INT_NULL, "delayed": INT_NULL})),
    "sns-ls": array(obj({"name": S, "arn": S, "subscriptions": AWS_OBJECTS})),
    "ddb-ls": array(
        obj(
            {
                "name": S,
                "partition_key": obj({"name": S, "type": S}),
                "sort_key": {"oneOf": [{"type": "null"}, obj({"name": S, "type": S})]},
                "item_count": INT_NULL,
                "status": S_NULL,
            }
        )
    ),
    "kinesis-read-line": obj({"shard": S, "sequence": S, "key": S, "data": S, "arrived": S_NULL}),
    "cwlogs-ls": array(from_type(_log_group())),
    "cwlogs-tail-line": from_type(_log_line()),
    "api-ls": array(from_type(_api_out())),
    "api-routes": array(from_type(_api_route())),
    "api-invoke": from_type(_api_invoke()),
    "cognito-ls": array(from_type(_cognito_pool())),
    "cognito-pool-create": from_type(_cognito_created()),
    "cognito-users": array(from_type(_cognito_user())),
    "cognito-token": from_type(_cognito_token()),
    "cognito-credentials": from_type(_cognito_credentials()),
    "kms-ls": array(from_type(_kms_key())),
    "appconfig-ls": array(from_type(_appconfig_app())),
    "appconfig-get": from_type(_appconfig_get()),
    "firehose-ls": array(from_type(_firehose_stream())),
    "firehose-put": from_type(_firehose_put()),
    "ecr-ls": array(from_type(_ecr_repository())),
    "ecs-ls": array(from_type(_ecs_cluster())),
    "glue-ls": array(from_type(_glue_table())),
    "athena-query": from_type(_athena_query()),
    "stack-ls": array(from_type(_stack_out())),
    "stack-events-line": from_type(_stack_event()),
    "stack-outputs": array(from_type(_stack_output())),
    "stack-deploy": from_type(_stack_deploy()),
    "ses-identities": array(from_type(_ses_identity())),
    "ses-sent": array(from_type(_ses_sent())),
    "ses-sent-line": from_type(_ses_sent()),
    "events-schedules": array(from_type(_schedule())),
    "events-pipes": array(from_type(_pipe())),
    "aws-list": AWS_OBJECTS,
}

COMMANDS: dict[str, str] = {
    "status": "awsemu status --json",
    "status-all": "awsemu status --all --json",
    "overview": "awsemu overview --json",
    "doctor": "awsemu doctor --json",
    "fidelity": "awsemu fidelity --json",
    "fidelity-compare": "awsemu fidelity --compare VERSION --json",
    "fidelity-run": "awsemu fidelity run … --json",
    "check": "awsemu check --json",
    "check-iam": "awsemu check --iam --json",
    "explain": "awsemu explain [CALL] --json",
    "proxy-calls": "awsemu proxy calls --json",
    "proxy-status": "awsemu proxy status --json",
    "proxy-faults": "awsemu proxy faults --json",
    "proxy-shadow": "awsemu proxy shadow --json",
    "proxy-cost": "awsemu proxy cost --json",
    "issues": "awsemu issues SERVICE --json",
    "install-list": "awsemu install --list --json",
    "config-explain": "awsemu config explain --json",
    "snapshot-ls": "awsemu snapshot ls --json",
    "sqs-ls": "awsemu sqs ls --json",
    "sns-ls": "awsemu sns ls --json",
    "ddb-ls": "awsemu ddb ls --json",
    "kinesis-read-line": "awsemu kinesis read --json (each line)",
    "cwlogs-ls": "awsemu cwlogs ls --json",
    "cwlogs-tail-line": "awsemu cwlogs tail --json (each line)",
    "api-ls": "awsemu api ls --json",
    "api-routes": "awsemu api routes API --json",
    "api-invoke": "awsemu api invoke API [STAGE] METHOD PATH --json",
    "cognito-ls": "awsemu cognito ls --json",
    "cognito-pool-create": "awsemu cognito pool create NAME --json",
    "cognito-users": "awsemu cognito users POOL --json",
    "cognito-token": "awsemu cognito token POOL USER --json",
    "cognito-credentials": "awsemu cognito credentials POOL USER --json",
    "kms-ls": "awsemu kms ls --json",
    "appconfig-ls": "awsemu appconfig ls --json",
    "appconfig-get": "awsemu appconfig get APP ENV PROFILE --json",
    "firehose-ls": "awsemu firehose ls --json",
    "firehose-put": "awsemu firehose put STREAM DATA --json",
    "ecr-ls": "awsemu ecr ls --json",
    "ecs-ls": "awsemu ecs ls --json",
    "glue-ls": "awsemu glue ls --json",
    "athena-query": "awsemu athena query SQL --json",
    "stack-ls": "awsemu stack ls --json",
    "stack-events-line": "awsemu stack events NAME --json (each line)",
    "stack-outputs": "awsemu stack outputs NAME --json",
    "stack-deploy": "awsemu stack deploy TEMPLATE --json",
    "ses-identities": "awsemu ses identities --json",
    "ses-sent": "awsemu ses sent --json",
    "ses-sent-line": "awsemu ses sent --follow --json (each line)",
    "events-schedules": "awsemu events schedules --json",
    "events-pipes": "awsemu events pipes --json",
    "aws-list": "lists of AWS resources as AWS returns them (s3 ls, lambda ls, sfn ls, secrets ls, ssm ls…)",
}


def document(name: str, base_url: str) -> dict[str, Any]:
    """The published schema: ``$schema``, ``$id`` and a title around :data:`SCHEMAS` [name]."""
    return {"$schema": DRAFT, "$id": f"{base_url}/{name}.schema.json", "title": COMMANDS[name], **SCHEMAS[name]}
