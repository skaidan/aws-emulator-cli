"""AWS Image Builder (v0.18).

Image pipelines and images. Score 88.9%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report


def _image_pipelines(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_image_pipelines", "imagePipelineList")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Image Builder image pipelines by name."""
    return sorted(p.get("name", "") for p in _image_pipelines(c))


def details(port: int, name: str) -> Any:
    """The image pipeline by name."""
    c = clients.client("imagebuilder", port)
    for p in _image_pipelines(c):
        if p.get("name") == name:
            return p
    raise RuntimeErrorWithHint(f"no Image Builder pipeline '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:imagebuilder:REGION:ACCOUNT:image-pipeline/ID``."""
    if a.kind == "image-pipeline" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Image Builder pipeline in {full}")


SERVICE = Service(
    name="imagebuilder",
    alias="image-builder",
    label="Image Builder image pipelines",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("image-pipeline", names),
    completions={"image-pipeline": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
