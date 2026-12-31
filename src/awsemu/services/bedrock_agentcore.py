"""AWS Bedrock AgentCore (v0.18).

Agent runtimes. Score: control 83.6%, runtime 75.0%.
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


def _agent_runtimes(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_agent_runtimes", "agentRuntimeSummaries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Bedrock AgentCore agent runtimes by name."""
    return sorted(r.get("agentRuntimeName", "") for r in _agent_runtimes(c))


def details(port: int, name: str) -> Any:
    """The agent runtime by name."""
    c = clients.client("bedrock-agentcore", port)
    for r in _agent_runtimes(c):
        if r.get("agentRuntimeName") == name:
            return r
    raise RuntimeErrorWithHint(f"no Bedrock AgentCore runtime '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:bedrock-agentcore:REGION:ACCOUNT:agent-runtime/NAME``."""
    if a.kind == "agent-runtime" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Bedrock AgentCore runtime in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Bedrock AgentCore agent runtimes by name: created once, never changed or deleted."""
    c = clients.client("bedrock-agentcore", port)
    for entry in seed.section("bedrock_agentcore_agent_runtimes"):
        name = entry["name"]
        try:
            existing = next((r for r in _agent_runtimes(c) if r.get("agentRuntimeName") == name), None)
            if existing:
                report.add("bedrock agentcore agent runtime", name, "unchanged")
                continue
            args: dict[str, Any] = {"agentRuntimeName": name}
            if entry.get("agentRuntimeRole"):
                args["agentRuntimeRole"] = entry["agentRuntimeRole"]
            if entry.get("description"):
                args["description"] = entry["description"]
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_agent_runtime(**args)
            report.add("bedrock agentcore agent runtime", name, "created")
        except Exception as exc:
            report.add("bedrock agentcore agent runtime", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``bedrock_agentcore_agent_runtimes`` from the emulator."""
    out: list[dict[str, Any]] = []
    for r in _agent_runtimes(c):
        entry: dict[str, Any] = {"name": r.get("agentRuntimeName", "")}
        if r.get("agentRuntimeArn"):
            entry["agent_runtime_arn"] = r["agentRuntimeArn"]
        if r.get("status"):
            entry["status"] = r["status"]
        if r.get("description"):
            entry["description"] = r["description"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("bedrock-agentcore", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Bedrock AgentCore agent runtimes are not imported from real accounts."""
    return []


SERVICE = Service(
    name="bedrock-agentcore-control",
    alias="bedrock-agentcore",
    arn="bedrock-agentcore",
    label="Bedrock AgentCore agent runtimes",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("agent-runtime", names),
    completions={"agent-runtime": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="bedrock_agentcore_agent_runtimes",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
