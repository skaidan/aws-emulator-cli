"""AWS End User Messaging (v0.18).

Origination numbers. Score 85.5%.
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


def _origination_numbers(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_origination_numbers", "OriginationNumbers")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """End User Messaging origination numbers by phone number."""
    return sorted(n.get("PhoneNumber", "") for n in _origination_numbers(c))


def details(port: int, name: str) -> Any:
    """The origination number by phone number."""
    c = clients.client("sms-voice", port)
    for n in _origination_numbers(c):
        if n.get("PhoneNumber") == name:
            return n
    raise RuntimeErrorWithHint(f"no End User Messaging origination number '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:sms-voice:REGION:ACCOUNT:origination-number/NUMBER``."""
    if a.kind == "origination-number" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no End User Messaging origination number in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """End User Messaging origination numbers by name: created once, never changed or deleted."""
    c = clients.client("sms-voice", port)
    for entry in seed.section("end_user_messaging_origination_numbers"):
        name = entry["name"]
        try:
            existing = next((n for n in _origination_numbers(c) if n.get("PhoneNumber") == name), None)
            if existing:
                report.add("end user messaging origination number", name, "unchanged")
                continue
            args: dict[str, Any] = {"PhoneNumber": name}
            if entry.get("iso_country_code"):
                args["IsoCountryCode"] = entry["iso_country_code"]
            if entry.get("message_type"):
                args["MessageType"] = entry["message_type"]
            if entry.get("two_channel_arn"):
                args["TwoChannelArn"] = entry["two_channel_arn"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_origination_number(**args)
            report.add("end user messaging origination number", name, "created")
        except Exception as exc:
            report.add("end user messaging origination number", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``end_user_messaging_origination_numbers`` from the emulator."""
    out: list[dict[str, Any]] = []
    for n in _origination_numbers(c):
        entry: dict[str, Any] = {"name": n.get("PhoneNumber", "")}
        if n.get("PhoneNumberArn"):
            entry["phone_number_arn"] = n["PhoneNumberArn"]
        if n.get("IsoCountryCode"):
            entry["iso_country_code"] = n["IsoCountryCode"]
        if n.get("MessageType"):
            entry["message_type"] = n["MessageType"]
        if n.get("TwoChannelArn"):
            entry["two_channel_arn"] = n["TwoChannelArn"]
        if n.get("MonthlyLeasePrice"):
            entry["monthly_lease_price"] = n["MonthlyLeasePrice"]
        if n.get("status"):
            entry["status"] = n["status"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("sms-voice", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """End User Messaging origination numbers are not imported from real accounts."""
    return []


SERVICE = Service(
    name="sms-voice",
    alias="end-user-messaging",
    label="End User Messaging origination numbers",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("origination-number", names),
    completions={"origination-number": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="end_user_messaging_origination_numbers",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
