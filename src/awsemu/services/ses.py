"""Amazon SES: verified identities (email addresses and domains) and the mail sent through the proxy.

The emulator keeps no sent mail anywhere readable (``GetSendStatistics`` only counts it), so ``sent`` reads
what the proxy logged with ``--bodies``.
"""

from __future__ import annotations

import base64
import binascii
import email
import email.policy
import json
import re
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING
from urllib.parse import parse_qsl

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..errors import UsageError
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report

BATCH = 100  # identities GetIdentityVerificationAttributes takes at once
SEND_SERVICES = ("ses", "sesv2")


@dataclass
class IdentityOut:
    """One identity in ``awsemu ses identities --json``."""

    identity: str
    type: str  # "EmailAddress" or "Domain"
    status: str  # "Pending", "Success", "Failed"…


@dataclass
class SentOut:
    """One message in ``awsemu ses sent --json``."""

    time: str
    sender: str
    to: list[str]
    cc: list[str]
    bcc: list[str]
    subject: str
    body: str
    operation: str


def kind(identity: str) -> str:
    return "EmailAddress" if "@" in identity else "Domain"


def names(c: Any) -> list[str]:
    return sorted(pages(c, "list_identities", "Identities"))


def identities(c: Any) -> list[IdentityOut]:
    found = names(c)
    status: dict[str, Any] = {}
    for i in range(0, len(found), BATCH):
        status |= c.get_identity_verification_attributes(Identities=found[i : i + BATCH])["VerificationAttributes"]
    return [IdentityOut(n, kind(n), status.get(n, {}).get("VerificationStatus", "")) for n in found]


def details(port: int, name: str) -> Any:
    c = clients.client("ses", port)
    attrs = clean(c.get_identity_verification_attributes(Identities=[name]))["VerificationAttributes"]
    if name not in attrs:
        raise UsageError(f"no SES identity {name}", "List them with: awsemu ses identities")
    return {"Identity": name, "Type": kind(name), **attrs[name]}


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:ses:REGION:ACCOUNT:identity/NAME``."""
    if a.kind == "identity" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no identity in {full}", "Use arn:aws:ses:REGION:ACCOUNT:identity/NAME.")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Identities by name; nothing is deleted. The emulator verifies them a few seconds later."""
    c = clients.client("ses", port)
    existing: set[str] | None = None
    for entry in seed.section("email_identities"):
        name = entry["name"]
        try:
            if existing is None:
                existing = set(names(c))
            if name in existing:
                report.add("ses identity", name, "unchanged")
                continue
            if "@" in name:
                c.verify_email_identity(EmailAddress=name)
            else:
                c.verify_domain_identity(Domain=name)
            existing.add(name)
            report.add("ses identity", name, "created")
        except Exception as exc:
            report.add("ses identity", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return [{"name": n} for n in names(clients.client("ses", port))]


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``email_identities`` of a real account (read-only): the names only."""
    out = [{"name": n} for n in names(realaccount.client(sess, "ses"))]
    if out:
        opts.notes.append(
            f"{len(out)} SES identity(ies): locally they verify themselves a few seconds after they're created"
        )
    return out


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Sending is $0.10 per 1,000 emails (one per call here, whatever the recipients); the rest is free."""
    op = call["operation"]
    return [("ses.email", 1)] if op.startswith("Send") and "Email" in op else []


# --------------------------------------------------------------------------- sent mail


def _form(text: str) -> dict[str, list[str]]:
    """A query-protocol body; ``Destination.ToAddresses.member.N`` keys become ``Destination.ToAddresses``."""
    out: dict[str, list[str]] = {}
    for k, v in parse_qsl(text, keep_blank_values=True):
        out.setdefault(re.sub(r"\.member\.\d+$", "", k), []).append(v)
    return out


def _raw(data: str, base: dict[str, Any]) -> dict[str, Any] | None:
    try:
        msg = email.message_from_bytes(base64.b64decode(data), policy=email.policy.default)
    except (binascii.Error, ValueError):
        return None
    part = msg.get_body(preferencelist=("plain", "html"))

    def addrs(h: str) -> list[str]:
        return [a.strip() for x in msg.get_all(h, []) for a in str(x).split(",") if a.strip()]

    return {
        "sender": base.get("sender") or str(msg["From"] or ""),
        "to": base.get("to") or addrs("To"),
        "cc": addrs("Cc"),
        "bcc": addrs("Bcc"),
        "subject": str(msg["Subject"] or ""),
        "body": part.get_content() if part else "",
    }


def parse_sent(call: dict[str, Any]) -> SentOut | None:
    """The message a logged ``SendEmail``/``SendRawEmail`` call sent, or None (not mail, failed, or no body logged)."""
    if call.get("service") not in SEND_SERVICES or call.get("status", 0) >= 400:
        return None
    op = call.get("operation", "")
    body = (call.get("request") or {}).get("body") or {}
    text = body.get("text")
    if op not in ("SendEmail", "SendRawEmail") or not text or body.get("truncated"):
        return None
    m: dict[str, Any]
    if call["service"] == "sesv2":
        try:
            req = json.loads(text)
        except ValueError:
            return None
        dest, content = req.get("Destination", {}), req.get("Content", {})
        simple = content.get("Simple", {})
        m = {
            "sender": req.get("FromEmailAddress", ""),
            "to": dest.get("ToAddresses", []),
            "cc": dest.get("CcAddresses", []),
            "bcc": dest.get("BccAddresses", []),
            "subject": simple.get("Subject", {}).get("Data", ""),
            "body": (simple.get("Body", {}).get("Text") or simple.get("Body", {}).get("Html") or {}).get("Data", ""),
        }
        if "Raw" in content:
            m = _raw(content["Raw"].get("Data", ""), m) or m
    else:
        f = _form(text)

        def one(k: str) -> str:
            return (f.get(k) or [""])[0]

        m = {
            "sender": one("Source"),
            "to": f.get("Destination.ToAddresses") or f.get("Destinations", []),
            "cc": f.get("Destination.CcAddresses", []),
            "bcc": f.get("Destination.BccAddresses", []),
            "subject": one("Message.Subject.Data"),
            "body": one("Message.Body.Text.Data") or one("Message.Body.Html.Data"),
        }
        if op == "SendRawEmail":
            m = _raw(one("RawMessage.Data"), m) or m
    return SentOut(call["time"], operation=op, **m)


def sent(calls: list[dict[str, Any]], to: str | None = None) -> list[SentOut]:
    """The mail in a calls log, oldest first; ``to``: only messages to, cc or bcc that address."""
    found = [s for s in map(parse_sent, calls) if s]
    if to:
        found = [s for s in found if to.lower() in (a.lower() for a in (*s.to, *s.cc, *s.bcc))]
    return found


SERVICE = Service(
    name="ses",
    label="SES identities",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("ses identity", names),
    completions={"ses-identity": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="email_identities",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
