"""AWS Bedrock AgentCore (v0.18).

Agent runtimes and agents. Score: control 83.6%, runtime 75.0%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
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


SERVICE = Service(
    name="bedrock-agentcore-control",
    alias="bedrock-agentcore",
    label="Bedrock AgentCore agent runtimes",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("agent-runtime", names),
    completions={"agent-runtime": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
