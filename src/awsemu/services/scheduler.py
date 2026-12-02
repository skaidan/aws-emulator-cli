"""Amazon EventBridge Scheduler: schedules (one-off or recurring) and the groups they live in."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import UsageError
from ..grants import ensure_service_role
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages
from .events import is_local, shortcut_arn, shortcut_from_arn

if TYPE_CHECKING:
    from ..seeding import Report

DEFAULT_GROUP = "default"
DEFAULT_ZONE = "UTC"
ROLE_NAME = "awsemu-scheduler-role"


@dataclass
class ScheduleOut:
    """One schedule in ``awsemu events schedules --json``."""

    name: str
    group: str
    expression: str
    timezone: str
    state: str
    target: str


def _label(group: str, name: str) -> str:
    return name if group == DEFAULT_GROUP else f"{group}/{name}"


def _get(c: Any, label: str) -> dict[str, Any]:
    group, _, name = label.rpartition("/")
    return clean(c.get_schedule(Name=name, GroupName=group or DEFAULT_GROUP))


def schedules(c: Any, group: str | None = None) -> list[ScheduleOut]:
    """The schedules of ``group`` (default: every group); the list call has no expression, so one get for each."""
    out = []
    only: dict[str, Any] = {"GroupName": group} if group else {}
    for s in pages(c, "list_schedules", "Schedules", **only):
        g = c.get_schedule(Name=s["Name"], GroupName=s["GroupName"])
        out.append(
            ScheduleOut(
                s["Name"],
                s["GroupName"],
                g.get("ScheduleExpression", ""),
                g.get("ScheduleExpressionTimezone", DEFAULT_ZONE),
                g.get("State", ""),
                g.get("Target", {}).get("Arn", ""),
            )
        )
    return out


def names(c: Any) -> list[str]:
    return [_label(s["GroupName"], s["Name"]) for s in pages(c, "list_schedules", "Schedules")]


def details(port: int, name: str) -> Any:
    """``name`` is ``GROUP/NAME``, or just ``NAME`` in the default group."""
    return _get(clients.client("scheduler", port), name)


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:scheduler:REGION:ACCOUNT:schedule/GROUP/NAME``."""
    if a.kind == "schedule" and "/" in a.rest:
        return details(port, a.rest)
    raise UsageError(f"no schedule in {full}", "Use arn:aws:scheduler:REGION:ACCOUNT:schedule/GROUP/NAME.")


def _ensure_group(sc: Any, group: str) -> None:
    if group == DEFAULT_GROUP:
        return
    try:
        sc.get_schedule_group(Name=group)
    except client_error() as exc:
        if not is_error(exc, "ResourceNotFound"):
            raise
        sc.create_schedule_group(Name=group)


def _wanted(s: dict[str, Any], port: int) -> dict[str, Any]:
    role = s.get("role") or ensure_service_role(
        clients.client("iam", port), ROLE_NAME, "scheduler.amazonaws.com", "Created by awsemu for EventBridge schedules"
    )
    target = {"Arn": shortcut_arn(s["target"], port), "RoleArn": role}
    if s.get("input") is not None:
        target["Input"] = s["input"] if isinstance(s["input"], str) else json.dumps(s["input"])
    wanted = {
        "Name": s["name"],
        "GroupName": s.get("group", DEFAULT_GROUP),
        "ScheduleExpression": s["expression"],
        "ScheduleExpressionTimezone": s.get("timezone", DEFAULT_ZONE),
        "State": "ENABLED" if s.get("enabled", True) else "DISABLED",
        "FlexibleTimeWindow": {"Mode": "OFF"},
        "Target": target,
    }
    if s.get("description"):
        wanted["Description"] = s["description"]
    return wanted


def _same(cur: dict[str, Any], w: dict[str, Any]) -> bool:
    ends = ("Arn", "RoleArn", "Input")
    return (
        cur.get("ScheduleExpression") == w["ScheduleExpression"]
        and cur.get("ScheduleExpressionTimezone", DEFAULT_ZONE) == w["ScheduleExpressionTimezone"]
        and cur.get("State") == w["State"]
        and cur.get("Description", "") == w.get("Description", "")
        and [cur["Target"].get(k) for k in ends] == [w["Target"].get(k) for k in ends]
    )


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Schedules by group and name: created (with their group), updated when different, never deleted."""
    sc = clients.client("scheduler", port)
    for s in seed.section("schedules"):
        label = _label(s.get("group", DEFAULT_GROUP), s["name"])
        try:
            wanted = _wanted(s, port)
            _ensure_group(sc, wanted["GroupName"])
            try:
                cur = sc.get_schedule(Name=wanted["Name"], GroupName=wanted["GroupName"])
            except client_error() as exc:
                if not is_error(exc, "ResourceNotFound"):
                    raise
                sc.create_schedule(**wanted)
                result = "created"
            else:
                result = "unchanged"
                if not _same(cur, wanted):
                    sc.update_schedule(**wanted)
                    result = "updated"
            report.add("schedule", label, result, s["expression"])
        except Exception as exc:
            report.add("schedule", label, "failed", clients.describe_error(exc))


def _entries(c: Any, keep: Any) -> list[dict[str, Any]]:
    """``schedules`` for those of ``c``; ``keep(entry)`` says whether its target can stay."""
    out = []
    for s in pages(c, "list_schedules", "Schedules"):
        g = c.get_schedule(Name=s["Name"], GroupName=s["GroupName"])
        entry: dict[str, Any] = {"name": s["Name"]}
        if s["GroupName"] != DEFAULT_GROUP:
            entry["group"] = s["GroupName"]
        entry["expression"] = g["ScheduleExpression"]
        if g.get("ScheduleExpressionTimezone", DEFAULT_ZONE) != DEFAULT_ZONE:
            entry["timezone"] = g["ScheduleExpressionTimezone"]
        if g.get("State") == "DISABLED":
            entry["enabled"] = False
        if g.get("Description"):
            entry["description"] = g["Description"]
        entry["target"] = shortcut_from_arn(g["Target"]["Arn"])
        if g["Target"].get("Input"):
            entry["input"] = g["Target"]["Input"]
        role = g["Target"].get("RoleArn", "")
        if not role.endswith(f":role/{ROLE_NAME}"):
            entry["role"] = role
        if keep(entry):
            out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("scheduler", port), lambda entry: True)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``schedules`` of a real account (read-only), those whose target was imported too; roles stay behind."""

    def keep(entry: dict[str, Any]) -> bool:
        entry.pop("role", None)
        if not is_local(entry["target"], opts.data):
            label = _label(entry.get("group", DEFAULT_GROUP), entry["name"])
            opts.notes.append(f"schedule {label}: left out (its target isn't imported)")
            return False
        return True

    return _entries(realaccount.client(sess, "scheduler"), keep)


SERVICE = Service(
    name="scheduler",
    label="EventBridge schedules",
    names=names,
    details=details,
    describe=describe,
    alias="schedules",
    watch=names_snapshot("schedule", names),
    completions={"schedule": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="schedules",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "schedules are billed per invocation, which the proxy's log of API calls doesn't show"},
)
