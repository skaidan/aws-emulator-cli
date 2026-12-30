"""AWS Textract (v0.16, placeholder).

Score 66.7%. No real OCR model runs locally; the emulator answers with shaped
responses. Use it to test request shapes, error handling and retries.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..errors import RuntimeErrorWithHint
from . import COMPLETE_MAX, Service, names_snapshot

if TYPE_CHECKING:
    from ..seeding import Report


def names(c: Any) -> list[str]:
    """Textract has no listable control-plane resources; returns []."""
    return []


SERVICE = Service(
    name="textract",
    label="Textract document analysis",
    names=names,
    missing={
        "details": "no listable control-plane resources",
        "describe": "not yet",
        "watch": "no listable control-plane resources",
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
