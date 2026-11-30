"""Helpers for typed ``--json`` outputs (stdlib only: imports nothing from awsemu)."""

from __future__ import annotations

import dataclasses
from typing import Any

OPTIONAL = {"optional": True}  # dataclasses.field(default=None, metadata=OPTIONAL): absent, never null


def dump(obj: Any) -> Any:
    """``dataclasses.asdict``, minus OPTIONAL fields left at None (recursively, also in lists)."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        out = {}
        for f in dataclasses.fields(obj):
            value = getattr(obj, f.name)
            if value is None and f.metadata.get("optional"):
                continue
            out[f.name] = dump(value)
        return out
    if isinstance(obj, (list, tuple)):
        return [dump(x) for x in obj]
    if isinstance(obj, dict):
        return {k: dump(v) for k, v in obj.items()}
    return obj
