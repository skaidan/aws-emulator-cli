"""AWS CodeConnections (v0.17).

Connections. CodeStar Connections score is 82.8%.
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


def _connections(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_connections", "Connections")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """CodeConnections connections by name."""
    return sorted(cn.get("ConnectionName", "") for cn in _connections(c))


def details(port: int, name: str) -> Any:
    """The connection by name."""
    c = clients.client("codeconnections", port)
    for cn in _connections(c):
        if cn.get("ConnectionName") == name:
            return cn
    raise RuntimeErrorWithHint(f"no CodeConnections connection '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:codestar-connections:REGION:ACCOUNT:connection/ID``."""
    if a.kind == "connection" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CodeConnections connection in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """CodeConnections connections by name: created once, never changed or deleted."""
    c = clients.client("codeconnections", port)
    for entry in seed.section("codeconnections_connections"):
        name = entry["name"]
        try:
            existing = next((cn for cn in _connections(c) if cn.get("ConnectionName") == name), None)
            if existing:
                report.add("codeconnections connection", name, "unchanged")
                continue
            args: dict[str, Any] = {"ConnectionName": name}
            if entry.get("provider_type"):
                args["ProviderType"] = entry["provider_type"]
            if entry.get("host_arn"):
                args["HostArn"] = entry["host_arn"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_connection(**args)
            report.add("codeconnections connection", name, "created")
        except Exception as exc:
            report.add("codeconnections connection", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``codeconnections_connections`` from the emulator."""
    out: list[dict[str, Any]] = []
    for cn in _connections(c):
        entry: dict[str, Any] = {"name": cn.get("ConnectionName", "")}
        if cn.get("ConnectionArn"):
            entry["arn"] = cn["ConnectionArn"]
        if cn.get("ProviderType"):
            entry["provider_type"] = cn["ProviderType"]
        if cn.get("HostArn"):
            entry["host_arn"] = cn["HostArn"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("codeconnections", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """CodeConnections connections are not imported from real accounts."""
    return []


SERVICE = Service(
    name="codeconnections",
    alias="code-connections",
    label="CodeConnections connections",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("connection", names),
    completions={"connection": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="codeconnections_connections",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
