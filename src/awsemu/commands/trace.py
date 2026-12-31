"""``awsemu trace``: follow a request across services — join proxy calls, CloudWatch Logs and Step Functions history."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import click

from .. import clients, project, ui
from ..context import Ctx, handle_errors, pass_ctx
from ..proxy import read_calls


@click.group()
def trace():
    """Follow a request across services by joining proxy calls, CloudWatch Logs and Step Functions history."""


@trace.command()
@click.option("--port", type=int, help="Emulator port (overrides awsemu.toml).")
@click.option("--last", "last", type=int, default=50, show_default=True, help="How many recent proxy calls to show.")
@click.option("--follow", is_flag=True, help="Keep polling for new calls.")
@click.option("--service", help="Filter by service name (e.g., lambda, dynamodb, states).")
@click.option("--resource", help="Filter by resource name or ARN.")
@click.option("--execution-arn", help="Step Functions execution ARN to include its history.")
@click.option("--log-group", help="CloudWatch Logs group to include (e.g., /aws/lambda/MyFunction).")
@click.option("--since", type=int, help="Show calls newer than this many seconds ago.")
@click.option("--json", is_flag=True, help="Output as JSON instead of table.")
@click.option("--no-calls", is_flag=True, help="Don't include proxy calls.")
@click.option("--no-logs", is_flag=True, help="Don't include CloudWatch Logs.")
@click.option("--no-sfn", is_flag=True, help="Don't include Step Functions history.")
@pass_ctx
@handle_errors
def trace_cmd(
    c: Ctx,
    port: int | None,
    last: int,
    follow: bool,
    service: str | None,
    resource: str | None,
    execution_arn: str | None,
    log_group: str | None,
    since: int | None,
    json: bool,
    no_calls: bool,
    no_logs: bool,
    no_sfn: bool,
):
    """Show a unified timeline of proxy calls, CloudWatch Logs, and Step Functions history.

    This command correlates API calls from the proxy log with CloudWatch Logs
    and Step Functions execution history to give you a complete picture of what
    happened during a request or workflow.

    \b
    Examples:
      awsemu trace                       # last 50 calls
      awsemu trace --execution-arn arn:aws:states:...:execution:my-sm:exec-123
      awsemu trace --log-group /aws/lambda/MyFunction
      awsemu trace --service lambda --resource MyFunction --follow
    """
    proj = project.load()
    effective_port = port or (proj.port if proj else 9297)

    # Build filter criteria
    filters: dict[str, Any] = {}
    if service:
        filters["service"] = service
    if resource:
        filters["resource"] = resource
    if since:
        filters["since"] = since

    try:
        if json:
            _trace_json(effective_port, filters, last, follow, no_calls, no_logs, no_sfn, execution_arn, log_group)
        else:
            _trace_table(effective_port, filters, last, follow, no_calls, no_logs, no_sfn, execution_arn, log_group)
    except KeyboardInterrupt:
        pass


def _trace_json(
    port: int,
    filters: dict[str, Any],
    last: int,
    follow: bool,
    no_calls: bool,
    no_logs: bool,
    no_sfn: bool,
    execution_arn: str | None,
    log_group: str | None,
):
    """Output trace as JSON lines."""
    # This is a placeholder - full implementation would gather data from multiple sources
    ui.echo(json.dumps({
        "error": "JSON output not fully implemented yet",
        "hint": "Use --json flag with table output for now"
    }))


def _trace_table(
    port: int,
    filters: dict[str, Any],
    last: int,
    follow: bool,
    no_calls: bool,
    no_logs: bool,
    no_sfn: bool,
    execution_arn: str | None,
    log_group: str | None,
):
    """Display trace as a table."""
    ui.echo("Fetching timeline data...", style="muted")

    entries: list[dict[str, Any]] = []

    # 1. Get proxy calls
    if not no_calls:
        calls = _get_proxy_calls(port, last, follow)
        for call in calls:
            if _matches_filters(call, {"service": "service", "resource": "resource"}):
                entries.append(_format_call_entry(call))

    # 2. Get CloudWatch Logs
    if not no_logs and log_group:
        logs = _get_cloudwatch_logs(port, log_group)
        for log in logs:
            entries.append(_format_log_entry(log))

    # 3. Get Step Functions history
    if not no_sfn and execution_arn:
        sfn_events = _get_sfn_history(port, execution_arn)
        for event in sfn_events:
            entries.append(_format_sfn_entry(event))

    # Sort by timestamp
    entries.sort(key=lambda x: x.get("timestamp", ""))

    # Display
    if not entries:
        ui.echo("No entries found matching filters.", style="muted")
        return

    ui.table(
        ["time", "type", "service", "resource/operation", "status", "detail"],
        [
            [
                e["time"][:23] if e.get("time") else "",
                e.get("type", ""),
                e.get("service", ""),
                e.get("resource", e.get("operation", "")),
                e.get("status", ""),
                (e.get("detail", "") or "")[:80],
            ]
            for e in entries
        ],
    )


def _get_proxy_calls(port: int, last: int, follow: bool) -> list[dict[str, Any]]:
    """Read proxy calls from the log file."""
    proj = project.load()
    proxy_port = 0
    if project.load():
        try:
            proxy_port = project.load().proxy_port or 0
        except Exception:
            pass

    # Try to find the proxy log
    log_path = Path.home() / ".aws" / "emulator" / str(port) / "calls.jsonl"
    if not log_path.exists():
        return []

    calls = read_calls(log_path)
    if last:
        calls = calls[-last:]
    return calls


def _get_cloudwatch_logs(port: int, log_group: str) -> list[dict[str, Any]]:
    """Get CloudWatch Logs for a log group."""
    c = clients.client("logs", port)
    try:
        resp = c.filter_log_events(logGroupName=log_group, limit=100)
        return resp.get("events", [])
    except Exception:
        return []


def _get_sfn_history(port: int, execution_arn: str) -> list[dict[str, Any]]:
    """Get Step Functions execution history."""
    c = clients.client("stepfunctions", port)
    try:
        resp = c.get_execution_history(executionArn=execution_arn, reverseOrder=True, maxResults=100)
        return resp.get("events", [])
    except Exception:
        return []


def _matches_filters(call: dict[str, Any], filter_map: dict[str, str]) -> bool:
    """Check if a call matches the given filters."""
    for call_key, filter_key in filter_map.items():
        filter_value = call.get(filter_key)
        if filter_value and call.get(call_key) != filter_value:
            return False
    return True


def _format_call_entry(call: dict[str, Any]) -> dict[str, Any]:
    """Format a proxy call as a timeline entry."""
    return {
        "timestamp": call.get("time", ""),
        "time": call.get("time", "")[:23],
        "type": "call",
        "service": call.get("service", ""),
        "operation": call.get("operation", call.get("method", "") + " " + call.get("path", "")[:40]),
        "resource": call.get("resource", ""),
        "status": call.get("error") or str(call.get("status", "")),
        "latency_ms": call.get("latency_ms"),
        "detail": f"latency: {call.get('latency_ms', 0):.1f}ms" + (f" fault: {call['fault']}" if call.get("fault") else ""),
    }


def _format_log_entry(log: dict[str, Any]) -> dict[str, Any]:
    """Format a CloudWatch Logs entry as a timeline entry."""
    timestamp = log.get("timestamp", 0)
    dt = datetime.fromtimestamp(timestamp / 1000) if timestamp else datetime.now()
    return {
        "timestamp": dt.isoformat(),
        "time": dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
        "type": "log",
        "service": "cloudwatch-logs",
        "operation": "",
        "resource": "",
        "status": "",
        "detail": (log.get("message", "") or "")[:200],
    }


def _format_sfn_entry(event: dict[str, Any]) -> dict[str, Any]:
    """Format a Step Functions execution history event as a timeline entry."""
    timestamp = event.get("timestamp", 0)
    if timestamp:
        dt = datetime.fromtimestamp(timestamp)
    else:
        dt = datetime.now()
    event_type = event.get("type", "")
    details = event.get("stateEnteredEventDetails") or event.get("stateExitedEventDetails") or event.get("taskStateEnteredEventDetails") or {}
    name = details.get("name") or details.get("resource") or ""
    return {
        "timestamp": dt.isoformat(),
        "time": dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
        "type": "sfn",
        "service": "stepfunctions",
        "operation": event_type,
        "resource": name,
        "status": "",
        "detail": event_type + (f": {name}" if name else ""),
    }


from datetime import datetime