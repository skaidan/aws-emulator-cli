"""AWS Step Functions: state machines and executions."""

from __future__ import annotations

import json
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..grants import arn, ensure_service_role
from ..awserrors import client_error, is_error
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages
from ..arns import Arn

if TYPE_CHECKING:
    from ..seeding import Report


DEFAULT_ROLE_NAME = "awsemu-sfn-role"


def machine_arn(name: str) -> str:
    return name if name.startswith("arn:") else arn("states", f"stateMachine:{name}")


def machines(c: Any) -> list[str]:
    return pages(c, "list_state_machines", "stateMachines", "name")


def details(port: int, name: str) -> Any:
    s = clients.client("stepfunctions", port)
    machine = clean(s.describe_state_machine(stateMachineArn=machine_arn(name)))
    runs = s.list_executions(stateMachineArn=machine_arn(name), maxResults=10).get("executions", [])
    return {"StateMachine": machine, "Recent executions": runs}


def describe(a: Arn, port: int, full: str) -> Any:
    s = clients.client("stepfunctions", port)
    if a.kind == "execution":
        return clean(s.describe_execution(executionArn=full))
    return clean(s.describe_state_machine(stateMachineArn=full))


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    sf = clients.client("stepfunctions", port)
    for sm in seed.section("state_machines"):
        name = sm["name"]
        try:
            definition = seedlib.read_definition(sm, seed.base_dir)
            kind = "EXPRESS" if sm.get("express") else "STANDARD"
            target = arn("states", f"stateMachine:{name}")
            try:
                current = sf.describe_state_machine(stateMachineArn=target)
            except client_error() as exc:
                if not is_error(exc, "StateMachineDoesNotExist", "ResourceNotFound"):
                    raise
                role = ensure_service_role(
                    clients.client("iam", port),
                    DEFAULT_ROLE_NAME,
                    "states.amazonaws.com",
                    "Created by awsemu for Step Functions",
                )
                sf.create_state_machine(name=name, definition=json.dumps(definition), roleArn=role, type=kind)
                report.add("state_machine", name, "created", kind.lower())
                continue
            if current.get("type", "STANDARD") != kind:
                report.add(
                    "state_machine",
                    name,
                    "failed",
                    f"it's {current.get('type')} and the seed says {kind}: the type can't change; "
                    "delete it first (awsemu sfn rm)",
                )
                continue
            if json.loads(current["definition"]) != definition:
                sf.update_state_machine(stateMachineArn=target, definition=json.dumps(definition))
                report.add("state_machine", name, "updated", "definition")
            else:
                report.add("state_machine", name, "unchanged")
        except Exception as exc:
            report.add("state_machine", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    sf = clients.client("stepfunctions", port)
    machines = []
    for page in sf.get_paginator("list_state_machines").paginate():
        for m in page.get("stateMachines", []):
            d = sf.describe_state_machine(stateMachineArn=m["stateMachineArn"])
            entry = {"name": m["name"], "definition": json.loads(d["definition"])}
            if d.get("type") == "EXPRESS":
                entry["express"] = True
            machines.append(entry)
    return machines


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``state_machines`` of a real account (read-only), for ``awsemu seed import``."""
    sf = realaccount.client(sess, "stepfunctions")
    machines = []
    for page in sf.get_paginator("list_state_machines").paginate():
        for m in page.get("stateMachines", []):
            d = sf.describe_state_machine(stateMachineArn=m["stateMachineArn"])
            entry = {"name": m["name"], "definition": realaccount.localize(json.loads(d["definition"]), opts.account)}
            if d.get("type") == "EXPRESS":
                entry["express"] = True
            machines.append(entry)
    if machines:
        opts.notes.append(
            "state machine definitions point at the emulator's account and Region now; "
            "the resources they use must exist locally"
        )
    return machines


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """One state transition per execution started (real workflows have more)."""
    return [("stepfunctions.transition", 1)] if call["operation"] in ("StartExecution", "StartSyncExecution") else []


SERVICE = Service(
    name="stepfunctions",
    arn="states",
    alias="sfn",
    label="Step Functions",
    names=machines,
    details=details,
    describe=describe,
    watch=names_snapshot("state machine", machines),
    completions={
        "statemachine": lambda c, i: pages(c, "list_state_machines", "stateMachines", "name", cap=COMPLETE_MAX)
    },
    seed_section="state_machines",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
