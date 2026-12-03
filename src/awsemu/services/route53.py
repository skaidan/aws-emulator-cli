"""Amazon Route 53: hosted zones and their records (nothing answers DNS queries on the emulator)."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from ..paths import REGION
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report

DEFAULT_TTL = 300


def _zones(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_hosted_zones", "HostedZones")


def _id(zone: dict[str, Any]) -> str:
    return str(zone["Id"]).rsplit("/", 1)[-1]


def _fqdn(name: str) -> str:
    """The name as Route 53 lists it: lower case, a trailing dot, and ``*`` as ``\\052``."""
    return name.lower().rstrip(".").replace("*", "\\052") + "."


def _plain(name: str) -> str:
    return name.rstrip(".").replace("\\052", "*")


def _records(c: Any, zone_id: str) -> list[dict[str, Any]]:
    return pages(c, "list_resource_record_sets", "ResourceRecordSets", HostedZoneId=zone_id)


def names(c: Any) -> list[str]:
    """The zone names (without the final dot); the zone id where a private and a public zone share a name."""
    return unique_names([(_plain(z["Name"]), _id(z)) for z in _zones(c)])


def details(port: int, name: str) -> Any:
    """The zone, by name or id, with its record sets."""
    c = clients.client("route53", port)
    for z in _zones(c):
        if name in (_plain(z["Name"]), _id(z)):
            return {**clean(c.get_hosted_zone(Id=_id(z))), "RecordSets": _records(c, _id(z))}
    raise RuntimeErrorWithHint(f"no hosted zone '{name}'", "List them with 'awsemu overview -s route53'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:route53:::hostedzone/ID``."""
    if a.kind == "hostedzone" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no hosted zone in {full}", "Use arn:aws:route53:::hostedzone/ID.")


def _private(zone: dict[str, Any]) -> bool:
    return bool(zone.get("Config", {}).get("PrivateZone"))


def _wanted(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "Name": _fqdn(rec["name"]),
        "Type": rec["type"],
        "TTL": rec.get("ttl", DEFAULT_TTL),
        "ResourceRecords": [{"Value": v} for v in rec["values"]],
    }


def _values(rec: dict[str, Any]) -> list[str]:
    return sorted(x["Value"] for x in rec.get("ResourceRecords", []))


def _same(have: dict[str, Any], want: dict[str, Any]) -> bool:
    return have.get("TTL") == want["TTL"] and _values(have) == _values(want)


def _apply_zone(c: Any, entry: dict[str, Any]) -> tuple[str, str]:
    name, private = entry["name"], entry.get("private", False)
    zone = next((z for z in _zones(c) if _fqdn(z["Name"]) == _fqdn(name) and _private(z) == private), None)
    result = "unchanged"
    if zone is None:
        ask: dict[str, Any] = {
            "Name": name,
            "CallerReference": f"awsemu-{_fqdn(name)}-{'private' if private else 'public'}",
            "HostedZoneConfig": {"PrivateZone": private},
        }
        if private:
            ask["VPC"] = {"VPCRegion": REGION, "VPCId": entry["vpc"]}
        zone, result = c.create_hosted_zone(**ask)["HostedZone"], "created"
    have = {(_fqdn(r["Name"]), r["Type"]): r for r in _records(c, _id(zone))}
    # shortcut: one call for all changes; Route 53 allows 1000 changes in one, upgrade when a seed needs more
    changes = [
        {"Action": "UPSERT", "ResourceRecordSet": want}
        for want in (_wanted(r) for r in entry.get("records", []))
        if not (have.get((want["Name"], want["Type"])) and _same(have[(want["Name"], want["Type"])], want))
    ]
    if changes:
        c.change_resource_record_sets(HostedZoneId=_id(zone), ChangeBatch={"Changes": changes})
        result = result if result == "created" else "updated"
    return result, f"{len(entry.get('records', []))} records"


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Zones by name (and public or private): created when missing, records upserted when they differ; never deleted."""
    c = clients.client("route53", port)
    for entry in seed.section("hosted_zones"):
        try:
            result, detail = _apply_zone(c, entry)
            report.add("hosted zone", entry["name"], result, detail)
        except Exception as exc:
            report.add("hosted zone", entry["name"], "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str], *, keep_private: bool) -> list[dict[str, Any]]:
    """``hosted_zones`` for those of ``c``: zones with their records (not the apex NS and SOA, not aliases)."""
    out = []
    for z in _zones(c):
        if _private(z) and not keep_private:
            notes.append(f"private Route 53 zone {_plain(z['Name'])} left out: it needs a VPC")
            continue
        entry: dict[str, Any] = {"name": _plain(z["Name"])}
        if _private(z):
            entry["private"] = True
            entry["vpc"] = c.get_hosted_zone(Id=_id(z))["VPCs"][0]["VPCId"]
        records = []
        for r in _records(c, _id(z)):
            if _fqdn(r["Name"]) == _fqdn(z["Name"]) and r["Type"] in ("NS", "SOA"):
                continue
            if "AliasTarget" in r or "ResourceRecords" not in r:
                notes.append(
                    f"alias or special record {_plain(r['Name'])} ({r['Type']}) of zone {entry['name']} left out"
                )
                continue
            rec: dict[str, Any] = {"name": _plain(r["Name"]), "type": r["Type"]}
            if r.get("TTL", DEFAULT_TTL) != DEFAULT_TTL:
                rec["ttl"] = r["TTL"]
            rec["values"] = [v["Value"] for v in r["ResourceRecords"]]
            records.append(rec)
        if records:
            entry["records"] = records
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("route53", port), opts.notes, keep_private=True)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``hosted_zones`` of a real account (read-only): public zones with their records."""
    return _entries(realaccount.client(sess, "route53"), opts.notes, keep_private=False)


SERVICE = Service(
    name="route53",
    label="Route 53 hosted zones",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("hosted-zone", names),
    completions={"hosted-zone": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="hosted_zones",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={
        "cost": "zones and queries are billed by the month and by the million, which the proxy's log doesn't show"
    },
)
