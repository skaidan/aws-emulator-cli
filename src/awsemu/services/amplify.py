"""AWS Amplify (v0.18).

Apps. Score 83.3%.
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


def _apps(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_apps", "apps")
    except Exception:
        return []


def names(c: Any) -> list[str]:
    """Amplify apps by name."""
    return sorted(a.get("name", "") for a in _apps(c))


def details(port: int, name: str) -> Any:
    """The app by name."""
    c = clients.client("amplify", port)
    for a in _apps(c):
        if a.get("name") == name:
            return a
    raise RuntimeErrorWithHint(f"no Amplify app '{name}'")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:amplify:REGION:ACCOUNT:apps/ID``."""
    if a.kind == "apps" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Amplify app in {full}")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Amplify apps by name: created once, never changed or deleted."""
    c = clients.client("amplify", port)
    for entry in seed.section("amplify_apps"):
        name = entry["name"]
        try:
            existing = next((a for a in _apps(c) if a.get("name") == name), None)
            if existing:
                report.add("amplify app", name, "unchanged")
                continue
            args: dict[str, Any] = {"name": name}
            if entry.get("repository"):
                args["repository"] = entry["repository"]
            if entry.get("oauth_token"):
                args["oauthToken"] = entry["oauth_token"]
            if entry.get("access_token"):
                args["accessToken"] = entry["access_token"]
            if entry.get("description"):
                args["description"] = entry["description"]
            if entry.get("environment_variables"):
                args["environmentVariables"] = entry["environment_variables"]
            if entry.get("enable_auto_branch_creation") is not None:
                args["enableAutoBranchCreation"] = entry["enable_auto_branch_creation"]
            if entry.get("build_spec"):
                args["buildSpec"] = entry["build_spec"]
            c.create_app(**args)
            report.add("amplify app", name, "created")
        except Exception as exc:
            report.add("amplify app", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``amplify_apps`` from the emulator."""
    out: list[dict[str, Any]] = []
    for a in _apps(c):
        entry: dict[str, Any] = {"name": a.get("name", "")}
        if a.get("repository"):
            entry["repository"] = a["repository"]
        if a.get("description"):
            entry["description"] = a["description"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("amplify", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Amplify apps are not imported from real accounts."""
    return []


SERVICE = Service(
    name="amplify",
    label="Amplify apps",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("app", names),
    completions={"app": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="amplify_apps",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
