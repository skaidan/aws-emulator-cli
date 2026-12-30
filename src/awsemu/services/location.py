"""AWS Location Service (v0.18).

Places, routes and maps. Score: places 96.3%, routes 86.5%, maps 64.3%.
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


def _place_indexes(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_place_indexes", "Entries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Location Service place indexes by name."""
    return sorted(e.get("PlaceIndexName", "") for e in _place_indexes(c))


def details(port: int, name: str) -> Any:
    """The place index by name."""
    c = clients.client("location", port)
    for e in _place_indexes(c):
        if e.get("PlaceIndexName") == name:
            return e
    raise RuntimeErrorWithHint(f"no Location Service place index '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:geo:REGION:ACCOUNT:place-index/NAME``."""
    if a.kind == "place-index" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Location Service place index in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Location Service place indexes by name: created once, never changed or deleted."""
    c = clients.client("location", port)
    for entry in seed.section("location_service_place_indexes"):
        name = entry["name"]
        try:
            existing = next((e for e in _place_indexes(c) if e.get("PlaceIndexName") == name), None)
            if existing:
                report.add("location service place index", name, "unchanged")
                continue
            args: dict[str, Any] = {"IndexName": name}
            if entry.get("data_source"):
                args["DataSource"] = entry["data_source"]
            if entry.get("pricing_plan"):
                args["PricingPlan"] = entry["pricing_plan"]
            if entry.get("description"):
                args["Description"] = entry["description"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_place_index(**args)
            report.add("location service place index", name, "created")
        except Exception as exc:
            report.add("location service place index", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``location_service_place_indexes`` from the emulator."""
    out: list[dict[str, Any]] = []
    for e in _place_indexes(c):
        entry: dict[str, Any] = {"name": e.get("PlaceIndexName", "")}
        if e.get("DataSource"):
            entry["data_source"] = e["DataSource"]
        if e.get("PricingPlan"):
            entry["pricing_plan"] = e["PricingPlan"]
        if e.get("Description"):
            entry["description"] = e["Description"]
        if e.get("IndexArn"):
            entry["index_arn"] = e["IndexArn"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("location", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Location Service place indexes are not imported from real accounts."""
    return []


SERVICE = Service(
    name="geo",
    alias="location-service",
    label="Location Service place indexes",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("place-index", names),
    completions={"place-index": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="location_service_place_indexes",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
