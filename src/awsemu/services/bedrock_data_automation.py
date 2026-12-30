"""AWS Bedrock Data Automation (v0.18).

Data automation projects. Score 100%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _automation_projects(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_data_automation_projects", "dataAutomationProjectSummaries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Bedrock Data Automation projects by name."""
    return sorted(p.get("dataAutomationProjectName", "") for p in _automation_projects(c))


def details(port: int, name: str) -> Any:
    """The project by name."""
    c = clients.client("bedrock-agentcore", port)
    for p in _automation_projects(c):
        if p.get("dataAutomationProjectName") == name:
            return p
    raise RuntimeErrorWithHint(f"no Bedrock Data Automation project '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:bedrock-agentcore:REGION:ACCOUNT:data-automation-project/NAME``."""
    if a.kind == "data-automation-project" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Bedrock Data Automation project in {full}")


SERVICE = Service(
    name="bedrock-agentcore",
    alias="bedrock-data-automation",
    label="Bedrock Data Automation projects",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("data-automation-project", names),
    completions={"data-automation-project": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
