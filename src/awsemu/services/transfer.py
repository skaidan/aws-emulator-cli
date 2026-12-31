"""AWS Transfer Family (v0.18).

SFTP servers and users. Score 81.4%.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages
from ..seeding import Report

if TYPE_CHECKING:
    from ..seeding import Report


def _servers(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_servers", "Servers")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Transfer Family servers by id."""
    return sorted(s.get("ServerId", "") for s in _servers(c))


def details(port: int, name: str) -> Any:
    """The server by id."""
    c = clients.client("transfer", port)
    for s in _servers(c):
        if s.get("ServerId") == name:
            return s
    raise RuntimeErrorWithHint(f"no Transfer Family server '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:transfer:REGION:ACCOUNT:server/ID``."""
    if a.kind == "server" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Transfer Family server in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Transfer Family servers: created once, never changed or deleted."""
    c = clients.client("transfer", port)
    for entry in seed.section("transfer_family_servers"):
        server_id = entry.get("server_id")
        if not server_id:
            report.add("transfer-family server", "<missing id>", "failed", "server_id required")
            continue
        try:
            existing = next((s for s in _servers(c) if s.get("ServerId") == server_id), None)
            if existing:
                report.add("transfer-family server", server_id, "unchanged")
                continue
            args: dict[str, Any] = {"ServerId": server_id}
            if entry.get("domain"):
                args["Domain"] = entry["domain"]
            if entry.get("endpoint_type"):
                args["EndpointType"] = entry["endpoint_type"]
            if entry.get("host_key"):
                args["HostKey"] = entry["host_key"]
            if entry.get("identity_provider_details"):
                args["IdentityProviderDetails"] = entry["identity_provider_details"]
            if entry.get("logging_role"):
                args["LoggingRole"] = entry["logging_role"]
            if entry.get("protocols"):
                args["Protocols"] = entry["protocols"]
            if entry.get("endpoint_details"):
                args["EndpointDetails"] = entry["endpoint_details"]
            if entry.get("security_policy_name"):
                args["SecurityPolicyName"] = entry["security_policy_name"]
            if entry.get("workflow_details"):
                args["WorkflowDetails"] = entry["workflow_details"]
            if entry.get("tags"):
                args["Tags"] = [{"Key": k, "Value": v} for k, v in entry["tags"].items()]
            c.create_server(**args)
            report.add("transfer-family server", server_id, "created")
        except Exception as exc:
            report.add("transfer-family server", server_id, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("transfer", port)
    for s in _servers(c):
        entry: dict[str, Any] = {"server_id": s.get("ServerId", "")}
        if s.get("Domain"):
            entry["domain"] = s["Domain"]
        if s.get("EndpointType"):
            entry["endpoint_type"] = s["EndpointType"]
        if s.get("Protocols"):
            entry["protocols"] = s["Protocols"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Transfer Family servers are not imported from real accounts."""
    return []


SERVICE = Service(
    name="transfer",
    alias="transfer-family",
    label="Transfer Family servers",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("server", names),
    completions={"server": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="transfer_family_servers",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
