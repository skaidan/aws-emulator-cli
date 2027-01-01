"""AWS IoT Core (v0.16, placeholder).

Things, policies and certificates. The roadmap says to add ``awsemu iot publish``
and ``awsemu iot subscribe`` on the data plane; the emulator's control-plane
score is low (69.2%) so those go through ``awsemu call iot ...`` for now.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Cost for IoT Core operations."""
    op = call.get("operation", "")
    # Data plane: Connect, Publish, Subscribe, Receive
    if op in ("Connect", "Publish", "Subscribe", "Unsubscribe", "Receive"):
        return [("iot.message", 1)]
    # Control plane (thing management, certificates, policies) - free
    if op in ("CreateThing", "DescribeThing", "ListThings", "UpdateThing", "DeleteThing",
              "CreateThingType", "DescribeThingType", "ListThingTypes", "DeleteThingType",
              "CreatePolicy", "GetPolicy", "ListPolicies", "DeletePolicy", "CreatePolicyVersion",
              "DeletePolicyVersion", "ListPolicyVersions", "SetDefaultPolicyVersion",
              "AttachPolicy", "DetachPolicy", "ListAttachedPolicies", "ListPrincipalPolicies",
              "CreateCertificateFromCsr", "DescribeCertificate", "ListCertificates",
              "UpdateCertificate", "DeleteCertificate", "RegisterCertificate",
              "RegisterCertificateWithoutCA", "AttachThingPrincipal", "DetachThingPrincipal",
              "ListThingPrincipals", "ListPrincipalThings"):
        return []
    return []


def _things(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_things", "things")


def _policies(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_policies", "policies")


def _certificates(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_certificates", "certificates")


def names(c: Any) -> list[str]:
    """IoT things (and, disambiguated, policies and certificates)."""
    pairs: list[tuple[str, str]] = [(t["thingName"], t["thingName"]) for t in _things(c)]
    pairs += [(p["policyName"], f"policy:{p['policyName']}") for p in _policies(c)]
    pairs += [(str(cert.get("certificateId", "")), f"cert:{cert.get('certificateId', '')}") for cert in _certificates(c)]
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The thing, policy or certificate by name/id."""
    c = clients.client("iot", port)
    for t in _things(c):
        if t["thingName"] == name:
            return c.describe_thing(thingName=name)["thing"]
    for p in _policies(c):
        if p["policyName"] == name:
            return c.get_policy(policyName=name)
    for cert in _certificates(c):
        cid = str(cert.get("certificateId", ""))
        if cid == name:
            return c.describe_certificate(certificateId=cid)
    raise RuntimeErrorWithHint(f"no IoT thing, policy or certificate '{name}'", "List them with 'awsemu iot ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:iot:REGION:ACCOUNT:thing/NAME`` (or policy/cert)."""
    if a.kind == "thing" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no IoT thing in {full}", "Use arn:aws:iot:REGION:ACCOUNT:thing/NAME.")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """IoT things by name: created once, never changed or deleted."""
    c = clients.client("iot", port)
    for entry in seed.section("iot_things"):
        name = entry["name"]
        try:
            existing = next((t for t in _things(c) if t["thingName"] == name), None)
            if existing:
                report.add("iot thing", name, "unchanged")
                continue
            args: dict[str, Any] = {"thingName": name}
            if entry.get("thing_type"):
                args["thingTypeName"] = entry["thing_type"]
            c.create_thing(**args)
            report.add("iot thing", name, "created")
        except Exception as exc:
            report.add("iot thing", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``iot_things`` from the emulator."""
    out: list[dict[str, Any]] = []
    for t in _things(c):
        entry: dict[str, Any] = {"name": t.get("thingName", "")}
        if t.get("thingTypeName"):
            entry["thing_type"] = t["thingTypeName"]
        if t.get("attributes"):
            entry["attributes"] = t["attributes"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("iot", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Not yet: IoT things are not imported from real accounts."""
    return []


SERVICE = Service(
    name="iot",
    label="IoT things, policies and certificates",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("thing", names),
    completions={"thing": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="iot_things",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
