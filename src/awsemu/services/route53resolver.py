"""AWS Route 53 Resolver (v0.17).

Resolver endpoints and rules. Overview/describe and seeds.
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


def _resolver_endpoints(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_resolver_endpoints", "ResolverEndpoints")
    except Exception:
        return []


def _resolver_rules(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_resolver_rules", "ResolverRules")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Route 53 Resolver endpoints and rules by id."""
    pairs: list[tuple[str, str]] = []
    for e in _resolver_endpoints(c):
        pairs.append((e.get("Id", ""), e.get("Id", "")))
    for r in _resolver_rules(c):
        pairs.append((r.get("Id", ""), r.get("Id", "")))
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The resolver endpoint or rule by id."""
    c = clients.client("route53resolver", port)
    for e in _resolver_endpoints(c):
        if e.get("Id") == name:
            return e
    for r in _resolver_rules(c):
        if r.get("Id") == name:
            return r
    raise RuntimeErrorWithHint(f"no Route 53 Resolver resource '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:route53resolver:REGION:ACCOUNT:resolver-endpoint/ID`` or resolver-rule."""
    if a.kind == "resolver-endpoint" and a.rest:
        return details(port, a.rest)
    if a.kind == "resolver-rule" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Route 53 Resolver resource in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Route 53 Resolver endpoints and rules by id: created once, never changed or deleted."""
    c = clients.client("route53resolver", port)
    for entry in seed.section("route53resolver_endpoints"):
        endpoint_id = entry["id"]
        try:
            existing = next((e for e in _resolver_endpoints(c) if e.get("Id") == endpoint_id), None)
            if existing:
                report.add("route53resolver endpoint", endpoint_id, "unchanged")
                continue
            args: dict[str, Any] = {}
            if entry.get("name"):
                args["Name"] = entry["name"]
            if entry.get("direction"):
                args["Direction"] = entry["direction"]
            if entry.get("ip_addresses"):
                args["IpAddresses"] = entry["ip_addresses"]
            if entry.get("security_group_ids"):
                args["SecurityGroupIds"] = entry["security_group_ids"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_resolver_endpoint(**args)
            report.add("route53resolver endpoint", endpoint_id, "created")
        except Exception as exc:
            report.add("route53resolver endpoint", endpoint_id, "failed", clients.describe_error(exc))

    for entry in seed.section("route53resolver_rules"):
        rule_id = entry["id"]
        try:
            existing = next((r for r in _resolver_rules(c) if r.get("Id") == rule_id), None)
            if existing:
                report.add("route53resolver rule", rule_id, "unchanged")
                continue
            args: dict[str, Any] = {}
            if entry.get("name"):
                args["Name"] = entry["name"]
            if entry.get("rule_type"):
                args["RuleType"] = entry["rule_type"]
            if entry.get("domain_name"):
                args["DomainName"] = entry["domain_name"]
            if entry.get("target_ips"):
                args["TargetIps"] = entry["target_ips"]
            if entry.get("resolver_endpoint_id"):
                args["ResolverEndpointId"] = entry["resolver_endpoint_id"]
            if entry.get("tags"):
                args["Tags"] = entry["tags"]
            c.create_resolver_rule(**args)
            report.add("route53resolver rule", rule_id, "created")
        except Exception as exc:
            report.add("route53resolver rule", rule_id, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``route53resolver_endpoints`` and ``route53resolver_rules`` from the emulator."""
    out: list[dict[str, Any]] = []
    for e in _resolver_endpoints(c):
        entry: dict[str, Any] = {"id": e.get("Id", "")}
        if e.get("Name"):
            entry["name"] = e["Name"]
        if e.get("Direction"):
            entry["direction"] = e["Direction"]
        if e.get("Status"):
            entry["status"] = e["Status"]
        out.append(entry)
    for r in _resolver_rules(c):
        entry: dict[str, Any] = {"id": r.get("Id", "")}
        if r.get("Name"):
            entry["name"] = r["Name"]
        if r.get("RuleType"):
            entry["rule_type"] = r["RuleType"]
        if r.get("DomainName"):
            entry["domain_name"] = r["DomainName"]
        if r.get("Status"):
            entry["status"] = r["Status"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("route53resolver", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Route 53 Resolver resources are not imported from real accounts."""
    return []


SERVICE = Service(
    name="route53resolver",
    alias="route53-resolver",
    label="Route 53 Resolver endpoints and rules",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("resolver-endpoint", names),
    completions={"resolver-endpoint": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="route53resolver_endpoints",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
