"""AWS Config (v0.17).

Configuration recorders and rules. Score 90.9%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _configuration_recorders(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "describe_configuration_recorders", "ConfigurationRecorders")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Config configuration recorders by name."""
    return sorted(r.get("name", "") for r in _configuration_recorders(c))


def details(port: int, name: str) -> Any:
    """The recorder by name."""
    c = clients.client("config", port)
    for r in _configuration_recorders(c):
        if r.get("name") == name:
            return r
    raise RuntimeErrorWithHint(f"no Config recorder '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:config:REGION:ACCOUNT:config-rule/NAME``."""
    if a.kind == "config-rule" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Config resource in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Config configuration recorders by name: created once, never changed or deleted."""
    c = clients.client("config", port)
    for entry in seed.section("config_configuration_recorders"):
        name = entry["name"]
        try:
            existing = next((r for r in _configuration_recorders(c) if r.get("name") == name), None)
            if existing:
                report.add("config recorder", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("role_arn"):
                args["roleARN"] = entry["role_arn"]
            if entry.get("recording_group"):
                args["RecordingGroup"] = entry["recording_group"]
            c.put_configuration_recorder(ConfigurationRecorder=args)
            report.add("config recorder", name, "created")
        except Exception as exc:
            report.add("config recorder", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``config_configuration_recorders`` from the emulator."""
    out: list[dict[str, Any]] = []
    for r in _configuration_recorders(c):
        entry: dict[str, Any] = {"name": r.get("name", "")}
        if r.get("roleARN"):
            entry["role_arn"] = r["roleARN"]
        if r.get("recordingGroup"):
            entry["recording_group"] = r["recordingGroup"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("config", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Config recorders are not imported from real accounts."""
    return []


SERVICE = Service(
    name="config",
    alias="aws-config",
    label="Config configuration recorders",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("recorder", names),
    completions={"recorder": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="config_configuration_recorders",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
