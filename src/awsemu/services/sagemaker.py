"""Amazon SageMaker (v0.17).

Notebooks, models, endpoints. Score 85.1%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _notebook_instances(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_notebook_instances", "NotebookInstances")


def names(c: Any) -> list[str]:
    """SageMaker notebook instances by name."""
    return sorted(n.get("NotebookInstanceName", "") for n in _notebook_instances(c))


def details(port: int, name: str) -> Any:
    """The notebook instance by name."""
    c = clients.client("sagemaker", port)
    for n in _notebook_instances(c):
        if n.get("NotebookInstanceName") == name:
            return n
    raise RuntimeErrorWithHint(f"no SageMaker notebook '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:sagemaker:REGION:ACCOUNT:notebook-instance/NAME``."""
    if a.kind == "notebook-instance" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no SageMaker notebook in {full}")


SERVICE = Service(
    name="sagemaker",
    label="SageMaker notebooks",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("notebook-instance", names),
    completions={"notebook-instance": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
