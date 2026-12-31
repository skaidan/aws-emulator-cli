"""AWS CloudWatch RUM (v0.17).

App monitors. Score 90.8%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages
from ..seeding import Report

if TYPE_CHECKING:
    from ..seeding import Report


def _app_monitors(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_app_monitors", "AppMonitors")


def names(c: Any) -> list[str]:
    """RUM app monitors by name."""
    return sorted(m.get("Name", "") for m in _app_monitors(c))


def details(port: int, name: str) -> Any:
    """The app monitor by name."""
    c = clients.client("rum", port)
    for m in _app_monitors(c):
        if m.get("Name") == name:
            return m
    raise RuntimeErrorWithHint(f"no RUM app monitor '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:rum:REGION:ACCOUNT:appmonitor/NAME``."""
    if a.kind == "appmonitor" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no RUM app monitor in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """RUM app monitors: created once, never changed or deleted."""
    c = clients.client("rum", port)
    for entry in seed.section("rum_app_monitors"):
        name = entry["name"]
        try:
            existing = next((m for m in _app_monitors(c) if m.get("Name") == name), None)
            if existing:
                report.add("rum app monitor", name, "unchanged")
                continue
            args: dict[str, Any] = {"Name": name}
            if entry.get("domain"):
                args["Domain"] = entry["domain"]
            if entry.get("app_monitor_configuration"):
                args["AppMonitorConfiguration"] = entry["app_monitor_configuration"]
            if entry.get("custom_events"):
                args["CustomEvents"] = entry["custom_events"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_app_monitor(**args)
            report.add("rum app monitor", name, "created")
        except Exception as exc:
            report.add("rum app monitor", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("rum", port)
    for m in _app_monitors(c):
        entry: dict[str, Any] = {"name": m.get("Name", "")}
        if m.get("Domain"):
            entry["domain"] = m["Domain"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """RUM app monitors are not imported from real accounts."""
    return []


SERVICE = Service(
    name="rum",
    label="CloudWatch RUM app monitors",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("appmonitor", names),
    completions={"appmonitor": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="rum_app_monitors",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
