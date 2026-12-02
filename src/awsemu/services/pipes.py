"""Amazon EventBridge Pipes: pipes from a source (a queue, stream…) to a target."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import UsageError
from ..grants import ensure_service_role
from ..waiting import until
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages
from .events import is_local, shortcut_arn, shortcut_from_arn

if TYPE_CHECKING:
    from ..seeding import Report

ROLE_NAME = "awsemu-pipes-role"
BUSY = ("CREATING", "UPDATING", "STARTING", "STOPPING", "DELETING")  # states in which a pipe can't be updated


@dataclass
class PipeOut:
    """One pipe in ``awsemu events pipes --json``."""

    name: str
    state: str
    source: str
    target: str


def pipes(c: Any) -> list[PipeOut]:
    return [
        PipeOut(p["Name"], p.get("CurrentState", ""), p.get("Source", ""), p.get("Target", ""))
        for p in pages(c, "list_pipes", "Pipes")
    ]


def names(c: Any) -> list[str]:
    return pages(c, "list_pipes", "Pipes", "Name")


def details(port: int, name: str) -> Any:
    return clean(clients.client("pipes", port).describe_pipe(Name=name))


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:pipes:REGION:ACCOUNT:pipe/NAME``."""
    if a.kind == "pipe" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no pipe in {full}", "Use arn:aws:pipes:REGION:ACCOUNT:pipe/NAME.")


def _filters(patterns: list[Any]) -> dict[str, Any]:
    return {"FilterCriteria": {"Filters": [{"Pattern": json.dumps(p)} for p in patterns]}}


def _patterns(pipe: dict[str, Any]) -> list[Any]:
    found = pipe.get("SourceParameters", {}).get("FilterCriteria", {}).get("Filters", [])
    return [json.loads(f["Pattern"]) for f in found]


def _settle(pp: Any, name: str) -> None:
    """Wait until the pipe can be updated (the emulator creates and updates pipes in the background)."""
    if not until(lambda: pp.describe_pipe(Name=name).get("CurrentState") not in BUSY, timeout=30):
        raise RuntimeError("the pipe is still busy (creating or updating)")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Pipes by name: created, updated when different (not the source), never deleted."""
    pp = clients.client("pipes", port)
    for p in seed.section("pipes"):
        name = p["name"]
        try:
            role = p.get("role") or ensure_service_role(
                clients.client("iam", port), ROLE_NAME, "pipes.amazonaws.com", "Created by awsemu for EventBridge Pipes"
            )
            source, target = shortcut_arn(p["source"], port), shortcut_arn(p["target"], port)
            state = "RUNNING" if p.get("enabled", True) else "STOPPED"
            patterns = [p["filter"]] if p.get("filter") else []
            try:
                cur = pp.describe_pipe(Name=name)
            except client_error() as exc:
                if not is_error(exc, "NotFound"):
                    raise
                args = {"Name": name, "Source": source, "Target": target, "RoleArn": role, "DesiredState": state}
                if p.get("description"):
                    args["Description"] = p["description"]
                if patterns:
                    args["SourceParameters"] = _filters(patterns)
                pp.create_pipe(**args)
                report.add("pipe", name, "created", f"{state.lower()}")
                continue
            if cur.get("Source") != source:
                raise RuntimeError("a pipe's source can't change: delete it first")
            if (
                cur.get("Target") == target
                and cur.get("RoleArn") == role
                and cur.get("DesiredState") == state
                and cur.get("Description", "") == p.get("description", "")
                and _patterns(cur) == patterns
            ):
                report.add("pipe", name, "unchanged")
                continue
            _settle(pp, name)
            pp.update_pipe(
                Name=name,
                Target=target,
                RoleArn=role,
                DesiredState=state,
                Description=p.get("description", ""),
                SourceParameters=_filters(patterns),
            )
            report.add("pipe", name, "updated")
        except Exception as exc:
            report.add("pipe", name, "failed", clients.describe_error(exc))


def _entries(c: Any, keep: Any) -> list[dict[str, Any]]:
    """``pipes`` for those of ``c``; ``keep(entry)`` says whether its source and target can stay."""
    out = []
    for item in pages(c, "list_pipes", "Pipes"):
        p = c.describe_pipe(Name=item["Name"])
        entry: dict[str, Any] = {
            "name": p["Name"],
            "source": shortcut_from_arn(p["Source"]),
            "target": shortcut_from_arn(p["Target"]),
        }
        patterns = _patterns(p)
        if patterns:
            entry["filter"] = patterns[0]
        if p.get("DesiredState") == "STOPPED":
            entry["enabled"] = False
        if p.get("Description"):
            entry["description"] = p["Description"]
        if not p.get("RoleArn", "").endswith(f":role/{ROLE_NAME}"):
            entry["role"] = p.get("RoleArn", "")
        if keep(entry):
            out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    try:
        return _entries(clients.client("pipes", port), lambda entry: True)
    except client_error() as exc:
        if not is_error(exc, "AmbiguousService"):
            raise
        # emulator 1.0.961: the pipes API (/v1/pipes) clashes with an API Gateway REST stage named "v1"
        opts.notes.append("skipped pipes: the emulator can't tell them from an API Gateway stage named v1")
        return []


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``pipes`` of a real account (read-only), those whose source and target were imported too; roles stay behind."""

    def keep(entry: dict[str, Any]) -> bool:
        entry.pop("role", None)
        if not (is_local(entry["source"], opts.data) and is_local(entry["target"], opts.data)):
            opts.notes.append(f"pipe {entry['name']}: left out (its source or target isn't imported)")
            return False
        return True

    return _entries(realaccount.client(sess, "pipes"), keep)


SERVICE = Service(
    name="pipes",
    label="EventBridge pipes",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("pipe", names),
    completions={"pipe": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="pipes",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "pipes are billed per request moved, which the proxy's log of API calls doesn't show"},
)
