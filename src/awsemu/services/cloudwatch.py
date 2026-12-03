"""Amazon CloudWatch: metric alarms in seeds (composite alarms and dashboards are listed or left alone)."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, clean, names_snapshot
from .events import is_local, shortcut_arn, shortcut_from_arn

if TYPE_CHECKING:
    from ..seeding import Report

TYPES = ["MetricAlarm", "CompositeAlarm"]  # DescribeAlarms gives metric alarms only unless asked
DEFAULT_PERIOD = 60


def _alarms(c: Any, types: list[str] = TYPES, **kwargs: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for page in c.get_paginator("describe_alarms").paginate(AlarmTypes=types, **kwargs):
        out += page.get("MetricAlarms", []) + page.get("CompositeAlarms", [])
    return out


def names(c: Any) -> list[str]:
    return [a["AlarmName"] for a in _alarms(c)]


def details(port: int, name: str) -> Any:
    """The alarm (metric or composite) as CloudWatch describes it, with its state."""
    found = _alarms(clients.client("cloudwatch", port), AlarmNames=[name])
    if not found:
        raise RuntimeErrorWithHint(f"no alarm '{name}'", "List them with 'awsemu overview -s cloudwatch'.")
    return clean(found[0])


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:cloudwatch:REGION:ACCOUNT:alarm:NAME``."""
    if a.kind == "alarm" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no alarm in {full}", "Use arn:aws:cloudwatch:REGION:ACCOUNT:alarm:NAME.")


def _wanted(entry: dict[str, Any], port: int) -> dict[str, Any]:
    return {
        "AlarmName": entry["name"],
        "AlarmDescription": entry.get("description", ""),
        "Namespace": entry["namespace"],
        "MetricName": entry["metric"],
        "Dimensions": [{"Name": k, "Value": v} for k, v in entry.get("dimensions", {}).items()],
        "Statistic": entry.get("statistic", "Average"),
        "Period": entry.get("period", DEFAULT_PERIOD),
        "Threshold": entry["threshold"],
        "ComparisonOperator": entry["comparison"],
        "EvaluationPeriods": entry.get("evaluation_periods", 1),
        "AlarmActions": [shortcut_arn(a, port) for a in entry.get("actions", [])],
    }


def _dims(dims: list[dict[str, str]]) -> list[tuple[str, str]]:
    return sorted((d["Name"], d["Value"]) for d in dims)


def _differs(have: dict[str, Any], want: dict[str, Any]) -> bool:
    """Whether the alarm isn't what ``want`` (the PutMetricAlarm arguments) says."""
    for key, value in want.items():
        if key == "Dimensions":
            same = _dims(have.get(key, [])) == _dims(value)
        elif key == "AlarmActions":
            same = sorted(have.get(key, [])) == sorted(value)
        else:
            same = have.get(key, "" if key == "AlarmDescription" else None) == value
        if not same:
            return True
    return False


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Metric alarms by name: put when missing or different (the call replaces the alarm); never deleted."""
    c = clients.client("cloudwatch", port)
    for entry in seed.section("alarms"):
        try:
            want = _wanted(entry, port)
            have = _alarms(c, ["MetricAlarm"], AlarmNames=[entry["name"]])
            if have and not _differs(have[0], want):
                report.add("alarm", entry["name"], "unchanged")
                continue
            c.put_metric_alarm(**want)
            report.add("alarm", entry["name"], "updated" if have else "created")
        except Exception as exc:
            report.add("alarm", entry["name"], "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str], local: Any) -> list[dict[str, Any]]:
    """``alarms`` for those of ``c``; ``local(shortcut)`` says whether an action's target is kept."""
    out = []
    skipped = 0
    for a in _alarms(c):
        if "MetricName" not in a or "Statistic" not in a:  # composite, metric math or percentile alarms
            skipped += 1
            continue
        entry: dict[str, Any] = {"name": a["AlarmName"], "namespace": a["Namespace"], "metric": a["MetricName"]}
        if a.get("Dimensions"):
            entry["dimensions"] = {d["Name"]: d["Value"] for d in a["Dimensions"]}
        entry |= {
            "statistic": a["Statistic"],
            "period": a["Period"],
            "threshold": a["Threshold"],
            "comparison": a["ComparisonOperator"],
            "evaluation_periods": a["EvaluationPeriods"],
        }
        actions = []
        for arn in a.get("AlarmActions", []):
            action = shortcut_from_arn(arn)
            if local(action):
                actions.append(action)
            else:
                notes.append(f"alarm {a['AlarmName']}: left out action {arn}")
        if actions:
            entry["actions"] = actions
        if a.get("AlarmDescription"):
            entry["description"] = a["AlarmDescription"]
        out.append(entry)
    if skipped:
        notes.append(f"{skipped} CloudWatch alarms left out: composite, metric math or percentile alarms")
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("cloudwatch", port), opts.notes, lambda action: True)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``alarms`` of a real account (read-only); actions only to topics imported too (never other targets)."""
    return _entries(
        realaccount.client(sess, "cloudwatch"), opts.notes, lambda a: "topic" in a and is_local(a, opts.data)
    )


SERVICE = Service(
    name="cloudwatch",
    label="CloudWatch alarms",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("alarm", names),
    completions={"alarm": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="alarms",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "metrics and alarms are billed by the month, which the proxy's log of calls doesn't show"},
)
