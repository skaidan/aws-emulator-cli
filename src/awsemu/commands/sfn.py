"""``awsemu sfn``: Step Functions state machines and executions."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import click

from .. import exitcodes
from .. import ui, waiting
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx, yes_option
from ..services.stepfunctions import DEFAULT_ROLE_NAME, machine_arn
from ..grants import ensure_service_role
from ._common import client_error, is_error, load_json_arg

FINAL = {"SUCCEEDED", "FAILED", "TIMED_OUT", "ABORTED"}
STATUS_STYLE = {"SUCCEEDED": "ok", "RUNNING": "info", "FAILED": "error", "TIMED_OUT": "error", "ABORTED": "warn"}


def read_definition(value: str) -> str:
    """A path to a .json/.asl.json file, or inline JSON."""
    path = Path(value)
    text = path.read_text(encoding="utf-8") if path.is_file() else value
    definition = load_json_arg(text, "definition")
    if not isinstance(definition, dict) or "States" not in definition:
        raise click.BadParameter("a state machine definition needs 'StartAt' and 'States'")
    return json.dumps(definition)


@click.group()
def sfn():
    """Step Functions: state machines and executions."""


@sfn.command(name="ls")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List state machines."""
    s = client("stepfunctions", c.port)
    machines = []
    for page in s.get_paginator("list_state_machines").paginate():
        machines += page.get("stateMachines", [])
    if as_json:
        ui.print_json(machines)
        return
    rows = [[m["name"], m.get("type", ""), str(m.get("creationDate", ""))[:19]] for m in machines]
    ui.table(
        ["state machine", "type", "created"],
        rows,
        empty="No state machines. Try 'awsemu sfn deploy NAME definition.json'.",
    )


@sfn.command(name="deploy")
@click.argument("name", shell_complete=complete("statemachine"))
@click.argument("definition")
@click.option("--express", is_flag=True, help="EXPRESS type (default STANDARD).")
@click.option("--role", metavar="ARN", help=f"Execution role (default: creates '{DEFAULT_ROLE_NAME}').")
@click.option("--watch", is_flag=True, help="Watch the definition file for changes and redeploy on save.")
@pass_ctx
@handle_errors
def deploy(c: Ctx, name: str, definition: str, express: bool, role: str | None, watch: bool):
    """Create or update a state machine from a file or inline JSON.

    \b
      awsemu sfn deploy hello flow.asl.json
      awsemu sfn deploy hello '{"StartAt": "Hi", "States": {"Hi": {"Type": "Pass", "End": true}}}'
      awsemu sfn deploy hello flow.asl.json --watch   # redeploy on every save
    """
    import time
    import os

    def _deploy_once() -> None:
        body = read_definition(definition)
        s = client("stepfunctions", c.port)
        target = machine_arn(name)
        try:
            s.describe_state_machine(stateMachineArn=target)
            exists = True
        except client_error() as exc:
            if not is_error(exc, "StateMachineDoesNotExist", "ResourceNotFound"):
                raise
            exists = False
        if exists:
            kwargs = {"stateMachineArn": target, "definition": body}
            if role:
                kwargs["roleArn"] = role
            s.update_state_machine(**kwargs)
            ui.success(f"updated {name}")
        else:
            role_arn = role or ensure_service_role(
                client("iam", c.port), DEFAULT_ROLE_NAME, "states.amazonaws.com", "Created by awsemu for Step Functions"
            )
            created = s.create_state_machine(
                name=name, definition=body, roleArn=role_arn, type="EXPRESS" if express else "STANDARD"
            )
            ui.success(f"created {name}")
            ui.echo(created["stateMachineArn"], "muted")

    if not watch:
        _deploy_once()
        return

    # Hot reload mode: watch the file for changes
    if not os.path.isfile(definition):
        ui.error(f"definition file '{definition}' not found", "Use a file path (not inline JSON) with --watch.")
        raise SystemExit(1)

    last_mtime = os.path.getmtime(definition)
    ui.success(f"deployed {name} (watching {definition} for changes...)", style="info")
    ui.echo("Press Ctrl+C to stop watching.", style="muted")

    import signal

    stopping = False

    def cleanup(signum=None, frame=None):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    while not stopping:
        time.sleep(1)
        try:
            mtime = os.path.getmtime(definition)
        except OSError:
            continue
        if mtime != last_mtime:
            last_mtime = mtime
            ui.echo(f"\n{definition} changed, redeploying...", style="info")
            try:
                _deploy_once()
            except Exception as exc:
                ui.error(f"redeploy failed: {exc}", "Fix the definition file and save again.")
    ui.success("stopped watching.")



def _history_error(s, execution_arn: str) -> str | None:
    """Find a readable cause in the execution history when the output has none."""
    try:
        events = s.get_execution_history(executionArn=execution_arn, reverseOrder=True, maxResults=20).get("events", [])
    except Exception:
        return None
    for e in events:
        for key, details in e.items():
            if (
                key.endswith("EventDetails")
                and isinstance(details, dict)
                and ("error" in details or "cause" in details)
            ):
                return f"{details.get('error', '')}: {details.get('cause', '')}".strip(": ")
    return None


@sfn.command(name="start")
@click.argument("name", shell_complete=complete("statemachine"))
@click.argument("input_json", required=False, default="{}")
@click.option("--file", "file_", type=click.File("r"), help="Input from a file ('-' = stdin).")
@click.option("--no-wait", is_flag=True, help="Start and return without waiting for the result.")
@click.option(
    "--timeout",
    type=float,
    default=120,
    show_default=True,
    metavar="SECONDS",
    help="How long to wait for the execution to finish.",
)
@click.option("--raw", is_flag=True, help="Print only the output JSON.")
@pass_ctx
@handle_errors
def start(c: Ctx, name: str, input_json: str, file_, no_wait: bool, timeout: float, raw: bool):
    """Start an execution and (by default) wait for its result."""
    if file_ is not None:
        input_json = file_.read()
    load_json_arg(input_json, "input")
    s = client("stepfunctions", c.port)
    exec_arn = s.start_execution(
        stateMachineArn=machine_arn(name), input=input_json, name=f"awsemu-{uuid.uuid4().hex[:12]}"
    )["executionArn"]
    if no_wait:
        ui.success("started")
        ui.echo(exec_arn, "muted")
        return
    last: dict = {}

    def finished() -> dict | None:
        last.update(s.describe_execution(executionArn=exec_arn))
        return dict(last) if last["status"] in FINAL else None

    d = waiting.poll(finished, timeout=timeout, interval=0.5)
    if d is None:
        raise click.ClickException(f"still {last['status']} after {timeout:.0f}s: {exec_arn}")
    output = d.get("output")
    if raw:
        click.echo(output or "")
        raise SystemExit(exitcodes.OK if d["status"] == "SUCCEEDED" else exitcodes.FAILED)
    if output:
        try:
            ui.print_json(json.loads(output))
        except ValueError:
            click.echo(output)
    took = (d["stopDate"] - d["startDate"]).total_seconds() if d.get("stopDate") else None
    if d["status"] == "SUCCEEDED":
        ui.success("SUCCEEDED" + (f" in {took:.2f}s" if took is not None else ""))
        return
    cause = " ".join(x for x in (d.get("error"), d.get("cause")) if x) or _history_error(s, exec_arn)
    ui.error(d["status"] + (f": {cause}" if cause else ""))
    raise SystemExit(exitcodes.FAILED)


@sfn.command(name="executions")
@click.argument("name", shell_complete=complete("statemachine"))
@click.option("-n", "--limit", type=int, default=20, show_default=True, help="How many executions.")
@json_option
@pass_ctx
@handle_errors
def executions(c: Ctx, name: str, limit: int, as_json: bool):
    """Recent executions of a state machine."""
    resp = client("stepfunctions", c.port).list_executions(stateMachineArn=machine_arn(name), maxResults=limit)
    if as_json:
        ui.print_json(resp.get("executions", []))
        return
    rows = [
        [
            e["name"],
            ui.styled(e["status"], STATUS_STYLE.get(e["status"])),
            str(e.get("startDate", ""))[:19],
            str(e.get("stopDate", "") or "")[:19],
        ]
        for e in resp.get("executions", [])
    ]
    ui.table(["execution", "status", "started", "stopped"], rows, empty="No executions yet.")


@sfn.command(name="rm")
@click.argument("name", shell_complete=complete("statemachine"))
@yes_option
@pass_ctx
@handle_errors
def rm(c: Ctx, name: str, yes: bool):
    """Delete a state machine."""
    if not yes:
        click.confirm(f"Delete state machine {name}?", abort=True)
    client("stepfunctions", c.port).delete_state_machine(stateMachineArn=machine_arn(name))
    ui.success(f"deleted {name}")


@sfn.group(name="activity")
def activity():
    """Step Functions activities: poll for tasks and run a local worker."""


@activity.command(name="work")
@click.argument("activity_arn", shell_complete=complete("activity"))
@click.option("--run", "run_cmd", required=True, help="Command to run for each activity task.")
@click.option("--timeout", type=float, default=60, show_default=True, metavar="SECONDS", help="How long to poll for tasks.")
@pass_ctx
@handle_errors
def activity_work(c: Ctx, activity_arn: str, run_cmd: str, timeout: float):
    """Poll an activity for tasks and run ``--run CMD`` for each one.

    Each task's input is passed to the command as an argument; the command's
    stdout is sent back as the task result (success or failure).
    """
    import shlex
    import subprocess
    import time

    s = client("stepfunctions", c.port)
    stop_at = time.monotonic() + timeout

    while time.monotonic() < stop_at:
        resp = s.get_activity_task(activityArn=activity_arn, workerName="awsemu")
        task_token = resp.get("taskToken")
        if not task_token:
            break  # no more tasks
        input_text = resp.get("input", "{}")
        try:
            completed = subprocess.run(
                shlex.split(run_cmd) + [input_text],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if completed.returncode == 0:
                s.send_task_success(taskToken=task_token, taskOutput=completed.stdout)
            else:
                s.send_task_failure(
                    taskToken=task_token,
                    error=f"exit-{completed.returncode}",
                    cause=completed.stderr[:1024],
                )
        except subprocess.TimeoutExpired:
            s.send_task_failure(taskToken=task_token, error="timeout", cause="worker exceeded 30 s")
    ui.success("activity worker stopped")


@activity.command(name="list")
@json_option
@pass_ctx
@handle_errors
def activity_list(c: Ctx, as_json: bool):
    """List activities."""
    resp = client("stepfunctions", c.port).list_activities()
    activities = resp.get("activities", [])
    if as_json:
        ui.print_json(activities)
        return
    rows = [[a["name"], a.get("activityArn", "")] for a in activities]
    ui.table(["activity", "arn"], rows, empty="No activities yet.")
