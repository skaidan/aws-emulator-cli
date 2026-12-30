"""AWS IoT Core (v0.16, placeholder).

Things, policies and certificates. The roadmap says to add ``awsemu iot publish``
and ``awsemu iot subscribe`` on the data plane; the emulator's control-plane
score is low (69.2%) so those go through ``awsemu call iot ...`` for now.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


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


SERVICE = Service(
    name="iot",
    label="IoT things, policies and certificates",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("thing", names),
    completions={"thing": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet: things, policies and certificates planned for v0.16 seeds",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
