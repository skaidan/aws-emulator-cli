"""AWS X-Ray: groups (listed) and sampling rules (in seeds); never traces."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, Snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report

DEFAULT = "Default"  # the group and the sampling rule every account has
ANY = "*"
# seed field -> (SamplingRule member, value when the seed leaves it out)
FIELDS = {
    "priority": ("Priority", None),
    "fixed_rate": ("FixedRate", None),
    "reservoir_size": ("ReservoirSize", 0),
    "service_name": ("ServiceName", ANY),
    "service_type": ("ServiceType", ANY),
    "host": ("Host", ANY),
    "http_method": ("HTTPMethod", ANY),
    "url_path": ("URLPath", ANY),
    "resource_arn": ("ResourceARN", ANY),
}


def _groups(c: Any) -> list[dict[str, Any]]:
    return pages(c, "get_groups", "Groups")


def _records(c: Any) -> list[dict[str, Any]]:
    return pages(c, "get_sampling_rules", "SamplingRuleRecords")


def _rules(c: Any) -> list[dict[str, Any]]:
    return [r["SamplingRule"] for r in _records(c)]


def group_names(c: Any) -> list[str]:
    return [g["GroupName"] for g in _groups(c) if g["GroupName"] != DEFAULT]


def rule_names(c: Any) -> list[str]:
    return [r["RuleName"] for r in _rules(c) if r["RuleName"] != DEFAULT]


def names(c: Any) -> list[str]:
    """Group names, then ``rule:NAME`` for each sampling rule (the ``Default`` group and rule are left out)."""
    return group_names(c) + [f"rule:{n}" for n in rule_names(c)]


def snapshot(c: Any) -> Snapshot:
    out: Snapshot = {("group", n): None for n in group_names(c)}
    out |= {("sampling rule", n): None for n in rule_names(c)}
    return out


def details(port: int, name: str) -> Any:
    """The group, or the sampling rule as ``rule:NAME``, as X-Ray describes it."""
    c = clients.client("xray", port)
    if name.startswith("rule:"):
        for r in _records(c):
            if r["SamplingRule"]["RuleName"] == name[5:]:
                return r
        raise RuntimeErrorWithHint(f"no sampling rule '{name[5:]}'", "List them with 'awsemu overview -s xray'.")
    for g in _groups(c):
        if g["GroupName"] == name:
            return g
    raise RuntimeErrorWithHint(f"no group '{name}'", "List them with 'awsemu overview -s xray'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:xray:REGION:ACCOUNT:group/NAME/ID`` or ``sampling-rule/NAME``."""
    if a.kind == "group" and a.rest:
        return details(port, a.rest.split("/", 1)[0])
    if a.kind == "sampling-rule" and a.rest:
        return details(port, f"rule:{a.rest}")
    raise UsageError(
        f"no group or sampling rule in {full}",
        "Use arn:aws:xray:REGION:ACCOUNT:group/NAME/ID or sampling-rule/NAME.",
    )


def _wanted(entry: dict[str, Any]) -> dict[str, Any]:
    """The ``SamplingRule`` members a seed entry says."""
    return {"RuleName": entry["name"]} | {
        member: entry.get(field, default) for field, (member, default) in FIELDS.items()
    }


def _differs(have: dict[str, Any], want: dict[str, Any]) -> bool:
    return any(abs(have.get(k, -1) - v) > 1e-9 if k == "FixedRate" else have.get(k) != v for k, v in want.items())


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Sampling rules by name: created, updated when different, never deleted (the ``Default`` rule only if named)."""
    c = clients.client("xray", port)
    for entry in seed.section("sampling_rules"):
        name = entry["name"]
        try:
            want = _wanted(entry)
            have = {r["RuleName"]: r for r in _rules(c)}.get(name)
            if have is None:
                c.create_sampling_rule(SamplingRule={**want, "Version": 1})
                report.add("sampling rule", name, "created")
            elif _differs(have, want):
                c.update_sampling_rule(SamplingRuleUpdate=want)
                report.add("sampling rule", name, "updated")
            else:
                report.add("sampling rule", name, "unchanged")
        except Exception as exc:
            report.add("sampling rule", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``sampling_rules`` for those of ``c``; the ``Default`` rule and rules with attributes are left out."""
    out = []
    for r in _rules(c):
        if r["RuleName"] == DEFAULT:
            continue
        if r.get("Attributes"):
            notes.append(f"sampling rule {r['RuleName']} left out: attributes can't be in a seed")
            continue
        entry: dict[str, Any] = {"name": r["RuleName"]}
        for field, (member, default) in FIELDS.items():
            if member in r and r[member] != default:  # what the seed would say anyway stays out
                entry[field] = r[member]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("xray", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``sampling_rules`` of a real account (read-only); never traces."""
    return _entries(realaccount.client(sess, "xray"), opts.notes)


SERVICE = Service(
    name="xray",
    label="X-Ray groups and sampling rules",
    names=names,
    details=details,
    describe=describe,
    watch=snapshot,
    completions={
        "xray-group": lambda c, i: group_names(c)[:COMPLETE_MAX],
        "sampling-rule": lambda c, i: rule_names(c)[:COMPLETE_MAX],
    },
    seed_section="sampling_rules",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "traces are billed by the million, which the proxy's log of calls doesn't count"},
)
