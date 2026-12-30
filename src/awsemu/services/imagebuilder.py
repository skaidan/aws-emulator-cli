"""AWS Image Builder (v0.18).

Image pipelines and images. Score 88.9%.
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


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Image Builder image pipelines by name: created once, never changed or deleted."""
    c = clients.client("imagebuilder", port)
    for entry in seed.section("imagebuilder_pipelines"):
        name = entry["name"]
        try:
            existing = next((p for p in _image_pipelines(c) if p.get("name") == name), None)
            if existing:
                report.add("image builder pipeline", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("image_recipe_arn"):
                args["imageRecipeArn"] = entry["image_recipe_arn"]
            if entry.get("infrastructure_configuration_arn"):
                args["infrastructureConfigurationArn"] = entry["infrastructure_configuration_arn"]
            if entry.get("distribution_configuration_arn"):
                args["distributionConfigurationArn"] = entry["distribution_configuration_arn"]
            if entry.get("tests"):
                args["tests"] = entry["tests"]
            if entry.get("schedule"):
                args["schedule"] = entry["schedule"]
            if entry.get("status"):
                args["status"] = entry["status"]
            if entry.get("description"):
                args["description"] = entry["description"]
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_image_pipeline(**args)
            report.add("image builder pipeline", name, "created")
        except Exception as exc:
            report.add("image builder pipeline", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``imagebuilder_pipelines`` from the emulator."""
    out: list[dict[str, Any]] = []
    for p in _image_pipelines(c):
        entry: dict[str, Any] = {"name": p.get("name", "")}
        if p.get("imageRecipeArn"):
            entry["image_recipe_arn"] = p["imageRecipeArn"]
        if p.get("infrastructureConfigurationArn"):
            entry["infrastructure_configuration_arn"] = p["infrastructureConfigurationArn"]
        if p.get("distributionConfigurationArn"):
            entry["distribution_configuration_arn"] = p["distributionConfigurationArn"]
        if p.get("status"):
            entry["status"] = p["status"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("imagebuilder", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Image Builder pipelines are not imported from real accounts."""
    return []


SERVICE = Service(
    name="imagebuilder",
    alias="image-builder",
    label="Image Builder image pipelines",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("image-pipeline", names),
    completions={"image-pipeline": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="imagebuilder_pipelines",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
