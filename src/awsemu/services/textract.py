"""AWS Textract (v0.17).

Score 66.7%. No real OCR model runs locally; the emulator answers with shaped
responses. Use it to test request shapes, error handling and retries.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def names(c: Any) -> list[str]:
    """Textract has no listable control-plane resources; returns []."""
    return []


SERVICE = Service(
    name="textract",
    label="Textract document analysis",
    names=names,
    seed_section="not yet",
    missing={
        "details": "no listable control-plane resources",
        "describe": "not yet",
        "watch": "not yet",
        "completions": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
