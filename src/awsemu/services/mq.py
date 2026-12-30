"""Amazon MQ (v0.17).

Brokers. Score 77.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _brokers(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_brokers", "BrokerSummaries")


def names(c: Any) -> list[str]:
    """Amazon MQ brokers by name."""
    return sorted(b.get("BrokerName", "") for b in _brokers(c))


def details(port: int, name: str) -> Any:
    """The broker by name."""
    c = clients.client("mq", port)
    for b in _brokers(c):
        if b.get("BrokerName") == name:
            return b
    raise RuntimeErrorWithHint(f"no Amazon MQ broker '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:mq:REGION:ACCOUNT:broker:NAME``."""
    if a.kind == "broker" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Amazon MQ broker in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Amazon MQ brokers by name: created once, never changed or deleted."""
    c = clients.client("mq", port)
    for entry in seed.section("amazon_mq_brokers"):
        name = entry["name"]
        try:
            existing = next((b for b in _brokers(c) if b.get("BrokerName") == name), None)
            if existing:
                report.add("amazon mq broker", name, "unchanged")
                continue
            args: dict[str, Any] = {
                "BrokerName": name,
                "BrokerType": entry.get("broker_type", "ACTIVEMQ"),
                "DeploymentMode": entry.get("deployment_mode", "SINGLE_INSTANCE"),
                "PubliclyAccessible": entry.get("publicly_accessible", False),
                "EngineVersion": entry.get("engine_version", "5.15.0"),
                "HostInstanceType": entry.get("host_instance_type", "mq.t3.micro"),
            }
            if entry.get("users"):
                args["Users"] = entry["users"]
            c.create_broker(**args)
            report.add("amazon mq broker", name, "created")
        except Exception as exc:
            report.add("amazon mq broker", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``amazon_mq_brokers`` from the emulator."""
    out: list[dict[str, Any]] = []
    for b in _brokers(c):
        entry: dict[str, Any] = {"name": b.get("BrokerName", "")}
        if b.get("BrokerType"):
            entry["broker_type"] = b["BrokerType"]
        if b.get("DeploymentMode"):
            entry["deployment_mode"] = b["DeploymentMode"]
        if b.get("EngineVersion"):
            entry["engine_version"] = b["EngineVersion"]
        if b.get("HostInstanceType"):
            entry["host_instance_type"] = b["HostInstanceType"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("mq", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Amazon MQ brokers are not imported from real accounts."""
    return []


SERVICE = Service(
    name="mq",
    label="Amazon MQ brokers",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("broker", names),
    completions={"broker": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="amazon_mq_brokers",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
