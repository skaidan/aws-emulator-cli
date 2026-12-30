"""AWS IoT SiteWise (v0.18).

Assets. Score 99.1%.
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


def _assets(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_assets", "assetSummaries")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """IoT SiteWise assets by name."""
    return sorted(a.get("name", "") for a in _assets(c))


def details(port: int, name: str) -> Any:
    """The asset by name."""
    c = clients.client("iotsitewise", port)
    for a in _assets(c):
        if a.get("name") == name:
            return a
    raise RuntimeErrorWithHint(f"no IoT SiteWise asset '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:iotsitewise:REGION:ACCOUNT:asset/ID``."""
    if a.kind == "asset" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no IoT SiteWise asset in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """IoT SiteWise assets by name: created once, never changed or deleted."""
    c = clients.client("iotsitewise", port)
    for entry in seed.section("iot_sitewise_assets"):
        name = entry["name"]
        try:
            existing = next((a for a in _assets(c) if a.get("name") == name), None)
            if existing:
                report.add("iot sitewise asset", name, "unchanged")
                continue
            args: dict[str, Any] = {"assetName": name}
            if entry.get("asset_model_id"):
                args["assetModelId"] = entry["asset_model_id"]
            if entry.get("description"):
                args["description"] = entry["description"]
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_asset(**args)
            report.add("iot sitewise asset", name, "created")
        except Exception as exc:
            report.add("iot sitewise asset", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``iot_sitewise_assets`` from the emulator."""
    out: list[dict[str, Any]] = []
    for a in _assets(c):
        entry: dict[str, Any] = {"name": a.get("name", "")}
        if a.get("assetModelId"):
            entry["asset_model_id"] = a["assetModelId"]
        if a.get("description"):
            entry["description"] = a["description"]
        if a.get("assetId"):
            entry["asset_id"] = a["assetId"]
        if a.get("assetArn"):
            entry["asset_arn"] = a["assetArn"]
        if a.get("status"):
            entry["status"] = a["status"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("iotsitewise", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """IoT SiteWise assets are not imported from real accounts."""
    return []


SERVICE = Service(
    name="iotsitewise",
    alias="iot-sitewise",
    label="IoT SiteWise assets",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("asset", names),
    completions={"asset": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="iot_sitewise_assets",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
