"""Amazon Keyspaces (for Apache Cassandra) (v0.17).

Keyspaces and tables. Score 83.3%.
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


def _keyspaces(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_keyspaces", "keyspaces")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Keyspaces keyspaces by name."""
    return sorted(k.get("keyspaceName", "") for k in _keyspaces(c))


def details(port: int, name: str) -> Any:
    """The keyspace by name."""
    c = clients.client("keyspaces", port)
    for k in _keyspaces(c):
        if k.get("keyspaceName") == name:
            return k
    raise RuntimeErrorWithHint(f"no Keyspaces keyspace '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:cassandra:REGION:ACCOUNT:keyspace/NAME``."""
    if a.kind == "keyspace" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Keyspaces keyspace in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Keyspaces keyspaces by name: created once, never changed or deleted."""
    c = clients.client("keyspaces", port)
    for entry in seed.section("keyspaces_keyspaces"):
        name = entry["name"]
        try:
            existing = next((k for k in _keyspaces(c) if k.get("keyspaceName") == name), None)
            if existing:
                report.add("keyspaces keyspace", name, "unchanged")
                continue
            c.create_keyspace(keyspaceName=name)
            report.add("keyspaces keyspace", name, "created")
        except Exception as exc:
            report.add("keyspaces keyspace", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``keyspaces_keyspaces`` from the emulator."""
    out: list[dict[str, Any]] = []
    for k in _keyspaces(c):
        entry: dict[str, Any] = {"name": k.get("keyspaceName", "")}
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("keyspaces", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Keyspaces keyspaces are not imported from real accounts."""
    return []


SERVICE = Service(
    name="keyspaces",
    arn="cassandra",
    label="Keyspaces keyspaces",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("keyspace", names),
    completions={"keyspace": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="keyspaces_keyspaces",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
