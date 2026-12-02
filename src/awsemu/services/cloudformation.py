"""AWS CloudFormation: stacks deployed from a template, and a check of what they really created.

Seeds are the recommended way to create state (the emulator's CloudFormation scores low). A stack can reach
``CREATE_COMPLETE`` without creating a resource, so ``deploy`` looks for each resource in its own service.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from .. import clients
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import AwsemuError, UsageError
from ..jsontypes import OPTIONAL
from ..waiting import poll
from . import COMPLETE_MAX, Service, names_snapshot, pages

# Resource types whose stacks reach CREATE_COMPLETE without creating anything, measured by deploying each one and
# asking its service (emulator 1.0.961; the fidelity data has no list of CloudFormation resource types).
# Used by `stack deploy` and `check`: update both numbers when you measure again.
KNOWN_MISSING_ON = "1.0.961"
KNOWN_MISSING = (
    "AWS::CloudTrail::EventDataStore",
    "AWS::CloudTrail::Trail",
    "AWS::Events::Archive",
    "AWS::Kinesis::StreamConsumer",
    "AWS::Lambda::Url",
    "AWS::SES::Template",
)
GAP = f"the emulator {KNOWN_MISSING_ON} reports it as created but doesn't create it"
CAPABILITIES = ("CAPABILITY_IAM", "CAPABILITY_NAMED_IAM", "CAPABILITY_AUTO_EXPAND")  # everything is local
SUCCESS = ("CREATE_COMPLETE", "UPDATE_COMPLETE")
REPLACEABLE = ("ROLLBACK_COMPLETE", "CREATE_FAILED", "REVIEW_IN_PROGRESS")  # can't be updated: deleted first
NO_CHANGES = ("didn't contain changes", "No updates are to be performed")  # a change set's reason
NOT_FOUND = ("NotFound", "NoSuch", "DoesNotExist", "NonExistent", "404")
TIMEOUT = 600.0


class StackError(AwsemuError):
    """A stack that doesn't exist, can't be deployed over, or didn't finish in time."""


@dataclass
class StackOut:
    """One stack in ``awsemu stack ls --json``."""

    name: str
    status: str
    created: str


@dataclass
class EventOut:
    """One stack event in ``awsemu stack events --json`` (the stack's own events have its name as ``resource``)."""

    id: str
    time: str
    resource: str
    type: str
    status: str
    reason: str | None = field(default=None, metadata=OPTIONAL)


@dataclass
class OutputOut:
    """One output in ``awsemu stack outputs --json``."""

    key: str
    value: str
    description: str


@dataclass
class ResourceCheck:
    """A stack resource and whether it is in its service: exists, missing, known gap or not checked."""

    logical: str
    type: str
    physical: str
    state: str
    note: str | None = field(default=None, metadata=OPTIONAL)


@dataclass
class DeployOut:
    """What ``awsemu stack deploy --json`` prints."""

    stack: str
    status: str
    changed: bool
    ok: bool  # the stack finished well and no resource is missing
    missing: int
    resources: list[ResourceCheck]
    reason: str | None = field(default=None, metadata=OPTIONAL)


# type -> (boto3 client, (client, physical id) -> something truthy when the resource is there)
CHECKS: dict[str, tuple[str, Callable[[Any, str], Any]]] = {
    "AWS::SQS::Queue": ("sqs", lambda c, p: c.get_queue_attributes(QueueUrl=p, AttributeNames=["QueueArn"])),
    "AWS::SNS::Topic": ("sns", lambda c, p: c.get_topic_attributes(TopicArn=p)),
    "AWS::S3::Bucket": ("s3", lambda c, p: c.head_bucket(Bucket=p)),
    "AWS::DynamoDB::Table": ("dynamodb", lambda c, p: c.describe_table(TableName=p)),
    "AWS::Lambda::Function": ("lambda", lambda c, p: c.get_function(FunctionName=p)),
    "AWS::IAM::Role": ("iam", lambda c, p: c.get_role(RoleName=p)),
    "AWS::SSM::Parameter": ("ssm", lambda c, p: c.get_parameter(Name=p)),
    "AWS::SecretsManager::Secret": ("secretsmanager", lambda c, p: c.describe_secret(SecretId=p)),
    "AWS::Kinesis::Stream": ("kinesis", lambda c, p: c.describe_stream_summary(StreamName=p)),
    "AWS::Events::Rule": ("events", lambda c, p: c.describe_rule(Name=p)),
    "AWS::Events::Archive": ("events", lambda c, p: c.describe_archive(ArchiveName=p)),
    "AWS::StepFunctions::StateMachine": ("stepfunctions", lambda c, p: c.describe_state_machine(stateMachineArn=p)),
    "AWS::Logs::LogGroup": (
        "logs",
        lambda c, p: any(g["logGroupName"] == p for g in c.describe_log_groups(logGroupNamePrefix=p)["logGroups"]),
    ),
    "AWS::KMS::Key": ("kms", lambda c, p: c.describe_key(KeyId=p)),
    "AWS::CloudTrail::Trail": ("cloudtrail", lambda c, p: c.get_trail(Name=p)),
}


def stacks(c: Any) -> list[StackOut]:
    found = pages(c, "describe_stacks", "Stacks")
    return [
        StackOut(s["StackName"], s["StackStatus"], s["CreationTime"].isoformat())
        for s in found
        if s["StackStatus"] != "DELETE_COMPLETE"
    ]


def names(c: Any) -> list[str]:
    return sorted(s.name for s in stacks(c))


def _stack(c: Any, name: str) -> dict[str, Any] | None:
    """The stack (a name or an id), or None when there is none."""
    try:
        return dict(c.describe_stacks(StackName=name)["Stacks"][0])
    except client_error() as exc:
        if is_error(exc, "ValidationError") and "does not exist" in str(exc):
            return None
        raise


def _need(c: Any, name: str) -> dict[str, Any]:
    found = _stack(c, name)
    if found is None:
        raise UsageError(f"no stack {name}", "List them with: awsemu stack ls")
    return found


def details(port: int, name: str) -> Any:
    """The stack with its resources."""
    c = clients.client("cloudformation", port)
    stack = _need(c, name)
    return {**stack, "Resources": c.describe_stack_resources(StackName=name)["StackResources"]}


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:cloudformation:REGION:ACCOUNT:stack/NAME/ID``."""
    if a.kind != "stack" or not a.rest:
        raise UsageError(f"no stack in {full}", "Use arn:aws:cloudformation:REGION:ACCOUNT:stack/NAME/ID.")
    return details(port, full)


# --------------------------------------------------------------------------- events


def events(c: Any, name: str) -> list[EventOut]:
    """The stack's events, oldest first."""
    _need(c, name)
    found = pages(c, "describe_stack_events", "StackEvents", StackName=name)
    return [
        EventOut(
            e["EventId"],
            e["Timestamp"].isoformat(),
            e.get("LogicalResourceId", ""),
            e.get("ResourceType", ""),
            e.get("ResourceStatus", ""),
            e.get("ResourceStatusReason") or None,
        )
        for e in reversed(found)
    ]


def follow(
    c: Any,
    name: str,
    seen: set[str] | None = None,
    interval: float = 1.0,
    timeout: float = TIMEOUT,
    sleep: Callable[[float], None] = time.sleep,
) -> Iterator[EventOut]:
    """New events (those not in ``seen``) until the stack is not in progress after at least one new event."""
    seen = set() if seen is None else seen
    deadline = time.monotonic() + timeout
    fresh = False
    while True:
        for ev in events(c, name):
            if ev.id not in seen:
                seen.add(ev.id)
                fresh = True
                yield ev
        stack = _stack(c, name)
        if fresh and (stack is None or not stack["StackStatus"].endswith("_IN_PROGRESS")):
            return
        if time.monotonic() > deadline:
            raise StackError(
                f"{name} was still in progress after {timeout:.0f} s", "Follow it with: awsemu stack events"
            )
        sleep(interval)


def outputs(c: Any, name: str) -> list[OutputOut]:
    return [
        OutputOut(o["OutputKey"], o["OutputValue"], o.get("Description", "")) for o in _need(c, name).get("Outputs", [])
    ]


# --------------------------------------------------------------------------- verify


def verify(port: int, name: str) -> list[ResourceCheck]:
    """Each resource of the stack, looked up in its own service where awsemu knows how."""
    found = clients.client("cloudformation", port).describe_stack_resources(StackName=name)["StackResources"]
    return [_check(port, r["LogicalResourceId"], r["ResourceType"], r.get("PhysicalResourceId", "")) for r in found]


def _check(port: int, logical: str, rtype: str, physical: str) -> ResourceCheck:
    if rtype not in CHECKS or not physical:
        if rtype in KNOWN_MISSING:
            return ResourceCheck(logical, rtype, physical, "known gap", GAP)
        return ResourceCheck(logical, rtype, physical, "not checked")
    service, there = CHECKS[rtype]
    try:
        state = "exists" if there(clients.client(service, port), physical) else "missing"
        return ResourceCheck(logical, rtype, physical, state)
    except client_error() as exc:
        if is_error(exc, *NOT_FOUND):
            return ResourceCheck(logical, rtype, physical, "missing")
        return ResourceCheck(logical, rtype, physical, "not checked", clients.describe_error(exc))


# --------------------------------------------------------------------------- deploy


def delete(c: Any, name: str, timeout: float = TIMEOUT, interval: float = 1.0, sleep: Any = None) -> None:
    """Delete the stack and wait until it is gone."""

    def gone() -> str | None:
        stack = _stack(c, name)
        if stack is None:
            return "DELETE_COMPLETE"
        return None if stack["StackStatus"].endswith("_IN_PROGRESS") else str(stack["StackStatus"])

    _need(c, name)
    c.delete_stack(StackName=name)
    status = poll(gone, timeout=timeout, interval=interval, sleep=sleep)
    if status != "DELETE_COMPLETE":
        raise StackError(f"stack {name} is {status or 'still being deleted'}", "See: awsemu stack events " + name)


def deploy(
    port: int,
    name: str,
    body: str,
    parameters: Mapping[str, str],
    on_event: Callable[[EventOut], None] | None = None,
    on_note: Callable[[str], None] | None = None,
    interval: float = 1.0,
    timeout: float = TIMEOUT,
    sleep: Any = None,
) -> DeployOut:
    """Create or update the stack through a change set, wait for it and verify what it made."""
    c = clients.client("cloudformation", port)
    sleep = sleep or time.sleep
    stack = _stack(c, name)
    if stack and stack["StackStatus"] in REPLACEABLE:
        if on_note:
            on_note(f"{name} is {stack['StackStatus']} and can't be updated: deleting it first")
        delete(c, name, timeout, interval, sleep)
        stack = None
    elif stack and not stack["StackStatus"].endswith("_COMPLETE"):
        raise StackError(f"stack {name} is {stack['StackStatus']}", "Wait for it (awsemu stack events NAME --follow).")
    kind = "UPDATE" if stack else "CREATE"
    change_set = f"awsemu-{int(time.time() * 1000)}"
    args: dict[str, Any] = {}
    if parameters:
        args["Parameters"] = [{"ParameterKey": k, "ParameterValue": v} for k, v in parameters.items()]
    c.create_change_set(
        StackName=name,
        ChangeSetName=change_set,
        ChangeSetType=kind,
        TemplateBody=body,
        Capabilities=list(CAPABILITIES),
        **args,
    )

    def ready() -> dict[str, Any] | None:
        d = c.describe_change_set(StackName=name, ChangeSetName=change_set)
        return dict(d) if d["Status"] in ("CREATE_COMPLETE", "FAILED") else None

    described = poll(ready, timeout=timeout, interval=interval, sleep=sleep)
    if described is None:
        raise StackError(f"the change set for {name} wasn't ready after {timeout:.0f} s")
    changed = described["Status"] == "CREATE_COMPLETE"
    if changed:
        seen = {e.id for e in events(c, name)} if stack else set()
        c.execute_change_set(StackName=name, ChangeSetName=change_set)
        for ev in follow(c, name, seen, interval, timeout, sleep):
            if on_event:
                on_event(ev)
    else:
        reason = described.get("StatusReason", "")
        try:
            if kind == "CREATE":
                c.delete_stack(StackName=name)  # the empty stack a failed first change set leaves
            else:
                c.delete_change_set(StackName=name, ChangeSetName=change_set)
        except client_error():
            pass  # the reason below matters more than a cleanup that failed
        if not any(text in reason for text in NO_CHANGES):
            raise StackError(f"the change set for {name} failed: {reason}")
    final = _need(c, name)
    ok = final["StackStatus"] in SUCCESS
    resources = verify(port, name) if ok else []
    missing = sum(r.state == "missing" for r in resources)
    return DeployOut(
        name,
        final["StackStatus"],
        changed,
        ok and not missing,
        missing,
        resources,
        final.get("StackStatusReason") or None,
    )


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """CloudFormation has no request charges."""
    return []


SERVICE = Service(
    name="cloudformation",
    label="CloudFormation stacks",
    names=names,
    details=details,
    describe=describe,
    alias="stacks",
    watch=names_snapshot("stack", names),
    completions={"stack": lambda c, i: names(c)[:COMPLETE_MAX]},
    cost=cost,
    missing={
        "apply": "seeds are the recommended way to create state; stacks are deployed with awsemu stack deploy",
        "export": "seeds are the recommended way to create state; stacks are deployed with awsemu stack deploy",
        "seed_import": "seeds are the recommended way to create state; stacks are deployed with awsemu stack deploy",
    },
)
