"""AWS Security Hub (v0.17).

Hub and standards. Score 82.8%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot
from ..seeding import Report

if TYPE_CHECKING:
    from ..seeding import Report


def names(c: Any) -> list[str]:
    """Security Hub has no listable control-plane resources at top level."""
    return []


def details(port: int, name: str) -> Any:
    """Describe the hub."""
    c = clients.client("securityhub", port)
    try:
        return c.describe_hub()["HubArn"]
    except Exception:
        raise RuntimeErrorWithHint(f"no Security Hub '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:securityhub:REGION:ACCOUNT:hub/default``."""
    raise UsageError(f"no Security Hub resource in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Security Hub: enable the hub once."""
    c = clients.client("securityhub", port)
    for entry in seed.section("securityhub_hub"):
        try:
            existing = c.describe_hub()
            if existing:
                report.add("securityhub hub", "default", "unchanged")
                continue
        except Exception:
            pass
        try:
            args: dict[str, Any] = {}
            if entry.get("enable") is not None:
                args["EnableSecurityHub"] = entry["enable"]
            if entry.get("control_finding_generator"):
                args["ControlFindingGenerator"] = entry["control_finding_generator"]
            if entry.get("auto_enable_controls") is not None:
                args["AutoEnableControls"] = entry["auto_enable_controls"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.enable_security_hub(**args)
            report.add("securityhub hub", "default", "created")
        except Exception as exc:
            report.add("securityhub hub", "default", "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("securityhub", port)
    try:
        hub = c.describe_hub()
        entry: dict[str, Any] = {"enable": True}
        out.append(entry)
    except Exception:
        pass
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Security Hub is not imported from real accounts."""
    return []


SERVICE = Service(
    name="securityhub",
    label="Security Hub",
    names=names,
    details=details,
    describe=describe,
    seed_section="securityhub_hub",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"watch": "not yet", "completions": "not yet", "cost": "not yet"},
)
