"""Amazon CloudFront (v0.17).

Distributions. KeyValueStore score is 0%. Overview/describe and seeds.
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


def _distributions(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_distributions", "DistributionList", "Items")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """CloudFront distributions by id/domain."""
    pairs: list[tuple[str, str]] = []
    for d in _distributions(c):
        pairs.append((d.get("Id", ""), d.get("DomainName", "")))
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The distribution by id."""
    c = clients.client("cloudfront", port)
    for d in _distributions(c):
        if d.get("Id") == name:
            return c.get_distribution(Id=name)["Distribution"]
    raise RuntimeErrorWithHint(f"no CloudFront distribution '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:cloudfront::ACCOUNT:distribution/ID``."""
    if a.kind == "distribution" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no CloudFront distribution in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """CloudFront distributions by id: created once, never changed or deleted."""
    c = clients.client("cloudfront", port)
    for entry in seed.section("cloudfront_distributions"):
        dist_id = entry["id"]
        try:
            existing = next((d for d in _distributions(c) if d.get("Id") == dist_id), None)
            if existing:
                report.add("cloudfront distribution", dist_id, "unchanged")
                continue
            args: dict[str, Any] = {}
            if entry.get("comment"):
                args["Comment"] = entry["comment"]
            if entry.get("default_root_object"):
                args["DefaultRootObject"] = entry["default_root_object"]
            if entry.get("enabled") is not None:
                args["Enabled"] = entry["enabled"]
            if entry.get("price_class"):
                args["PriceClass"] = entry["price_class"]
            if entry.get("viewer_protocol_policy"):
                args["ViewerProtocolPolicy"] = entry["viewer_protocol_policy"]
            if entry.get("origins"):
                args["Origins"] = entry["origins"]
            if entry.get("default_cache_behavior"):
                args["DefaultCacheBehavior"] = entry["default_cache_behavior"]
            if entry.get("cache_behaviors"):
                args["CacheBehaviors"] = entry["cache_behaviors"]
            if entry.get("custom_error_responses"):
                args["CustomErrorResponses"] = entry["custom_error_responses"]
            if entry.get("logging"):
                args["Logging"] = entry["logging"]
            if entry.get("price_class"):
                args["PriceClass"] = entry["price_class"]
            if entry.get("restrictions"):
                args["Restrictions"] = entry["restrictions"]
            if entry.get("web_acl_id"):
                args["WebACLId"] = entry["web_acl_id"]
            if entry.get("http_version"):
                args["HttpVersion"] = entry["http_version"]
            if entry.get("is_ipv6_enabled") is not None:
                args["IsIPV6Enabled"] = entry["is_ipv6_enabled"]
            c.create_distribution(**args)
            report.add("cloudfront distribution", dist_id, "created")
        except Exception as exc:
            report.add("cloudfront distribution", dist_id, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``cloudfront_distributions`` from the emulator."""
    out: list[dict[str, Any]] = []
    for d in _distributions(c):
        entry: dict[str, Any] = {"id": d.get("Id", "")}
        if d.get("DomainName"):
            entry["domain_name"] = d["DomainName"]
        if d.get("Status"):
            entry["status"] = d["Status"]
        if d.get("Comment"):
            entry["comment"] = d["Comment"]
        if d.get("Enabled") is not None:
            entry["enabled"] = d["Enabled"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("cloudfront", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """CloudFront distributions are not imported from real accounts."""
    return []


SERVICE = Service(
    name="cloudfront",
    label="CloudFront distributions",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("distribution", names),
    completions={"distribution": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="cloudfront_distributions",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
