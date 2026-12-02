"""AWS AppConfig: applications, environments, hosted configuration profiles, and what the data plane serves.

The emulator serves a profile's content (``appconfigdata``) only after a deployment, so a seed also deploys
each hosted profile to every environment it lists. The predefined ``AppConfig.AllAtOnce`` strategy bakes for ten
minutes, and the environment accepts no other deployment meanwhile, so awsemu uses its own strategy without bake time.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import AwsemuError, UsageError
from ..waiting import until
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report

FREEFORM = "AWS.Freeform"
FLAGS = "AWS.AppConfig.FeatureFlags"
STRATEGY = "awsemu-all-at-once"
JSON, TEXT = "application/json", "text/plain"
STAMPS = ("_createdAt", "_updatedAt")  # what the service adds to every feature flag it stores


class AppConfigError(AwsemuError):
    """Nothing to read for that application, environment and profile, or a seed asks for what AppConfig can't do."""


@dataclass
class AppOut:
    """One application in ``awsemu appconfig ls --json``."""

    name: str
    environments: list[str]
    profiles: list[str]


@dataclass
class ConfigOut:
    """What ``awsemu appconfig get --json`` prints: the configuration an app would receive."""

    application: str
    environment: str
    profile: str
    contentType: str
    content: Any  # parsed when the content type is JSON, text otherwise


def apps(c: Any) -> list[AppOut]:
    return [
        AppOut(
            a["Name"],
            sorted(pages(c, "list_environments", "Items", "Name", ApplicationId=a["Id"])),
            sorted(pages(c, "list_configuration_profiles", "Items", "Name", ApplicationId=a["Id"])),
        )
        for a in pages(c, "list_applications", "Items")
    ]


def names(c: Any) -> list[str]:
    return sorted(pages(c, "list_applications", "Items", "Name"))


def _app(c: Any, name: str) -> dict[str, Any]:
    """The application called ``name`` (or with that id)."""
    for a in pages(c, "list_applications", "Items"):
        if name in (a["Name"], a["Id"]):
            return dict(a)
    raise UsageError(f"no AppConfig application {name}", "List them with: awsemu appconfig ls")


def details(port: int, name: str) -> Any:
    """The application with its environments and profiles."""
    c = clients.client("appconfig", port)
    app = _app(c, name)
    return {
        **app,
        "Environments": pages(c, "list_environments", "Items", ApplicationId=app["Id"]),
        "ConfigurationProfiles": pages(c, "list_configuration_profiles", "Items", ApplicationId=app["Id"]),
    }


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:appconfig:REGION:ACCOUNT:application/ID``, or ``…/environment/ID`` or ``…/configurationprofile/ID``."""
    app, _, rest = a.rest.partition("/")
    if a.kind != "application" or not app:
        raise UsageError(f"no application in {full}", "Use arn:aws:appconfig:REGION:ACCOUNT:application/ID.")
    c = clients.client("appconfig", port)
    kind, _, ident = rest.partition("/")
    if kind == "environment" and ident:
        return clean(c.get_environment(ApplicationId=app, EnvironmentId=ident))
    if kind == "configurationprofile" and ident:
        return clean(c.get_configuration_profile(ApplicationId=app, ConfigurationProfileId=ident))
    return details(port, app)


# --------------------------------------------------------------------------- content


def _stamped(value: Any) -> Any:
    """``value`` without the timestamps the service adds to feature flags."""
    if isinstance(value, dict):
        return {k: _stamped(v) for k, v in value.items() if k not in STAMPS}
    return value


def _comparable(ptype: str, body: bytes, ctype: str) -> Any:
    if ctype == JSON:
        try:
            parsed = json.loads(body)
            return _stamped(parsed) if ptype == FLAGS else parsed
        except ValueError:
            pass
    return body


def _latest(c: Any, app_id: str, prof_id: str) -> dict[str, Any] | None:
    """The newest hosted version of a profile: ``{"number", "body", "type"}``."""
    versions = pages(
        c, "list_hosted_configuration_versions", "Items", ApplicationId=app_id, ConfigurationProfileId=prof_id
    )
    if not versions:
        return None
    number = max(v["VersionNumber"] for v in versions)
    got = c.get_hosted_configuration_version(ApplicationId=app_id, ConfigurationProfileId=prof_id, VersionNumber=number)
    return {"number": number, "body": got["Content"].read(), "type": got["ContentType"]}


def _wanted(p: dict[str, Any]) -> tuple[bytes, str]:
    """The bytes and content type a seed's ``content`` stands for."""
    content = p["content"]
    if isinstance(content, str):
        return content.encode(), p.get("content_type", TEXT)
    return json.dumps(content).encode(), p.get("content_type", JSON)


# --------------------------------------------------------------------------- seeds


def _strategy(c: Any) -> str:
    for s in pages(c, "list_deployment_strategies", "Items"):
        if s["Name"] == STRATEGY:
            return str(s["Id"])
    made = c.create_deployment_strategy(
        Name=STRATEGY,
        DeploymentDurationInMinutes=0,
        FinalBakeTimeInMinutes=0,
        GrowthFactor=100,
        ReplicateTo="NONE",
        Description="Created by awsemu: everything at once, no bake time",
    )
    return str(made["Id"])


def _deployed(c: Any, app_id: str, env_id: str, profile: str) -> str | None:
    """The version of the profile the environment's newest deployment (not rolled back) has."""
    # ListDeployments' summaries name the profile (ConfigurationName); they carry no profile id.
    found = [
        d
        for d in pages(c, "list_deployments", "Items", ApplicationId=app_id, EnvironmentId=env_id)
        if d.get("ConfigurationName") == profile and d["State"] != "ROLLED_BACK"
    ]
    return str(max(found, key=lambda d: d["DeploymentNumber"])["ConfigurationVersion"]) if found else None


def _deploy(c: Any, app_id: str, env_id: str, prof_id: str, version: int, strategy: str) -> None:
    number = c.start_deployment(
        ApplicationId=app_id,
        EnvironmentId=env_id,
        DeploymentStrategyId=strategy,
        ConfigurationProfileId=prof_id,
        ConfigurationVersion=str(version),
    )["DeploymentNumber"]

    def state() -> str:
        return str(c.get_deployment(ApplicationId=app_id, EnvironmentId=env_id, DeploymentNumber=number)["State"])

    # the environment takes no other deployment until this one is done
    if not until(lambda: state() in ("COMPLETE", "ROLLED_BACK"), timeout=30):
        raise RuntimeError("the deployment is still running after 30 s")
    if state() == "ROLLED_BACK":
        raise RuntimeError("the deployment was rolled back")


def _ensure(existing: dict[str, str], create: Any, name: str) -> bool:
    """Create ``name`` unless it's in ``existing`` (name -> id); whether it was created."""
    if name in existing:
        return False
    existing[name] = create(name)["Id"]
    return True


def _apply_profile(
    c: Any, app_id: str, envs: dict[str, str], profs: dict[str, str], p: dict[str, Any], strategy: Any
) -> tuple[str, str]:
    """``(result, detail)`` for one profile: its hosted version brought up to the seed and deployed everywhere."""
    ptype = p.get("type", FREEFORM)
    made = _ensure(
        profs,
        lambda n: c.create_configuration_profile(ApplicationId=app_id, Name=n, LocationUri="hosted", Type=ptype),
        p["name"],
    )
    prof_id = profs[p["name"]]
    latest = _latest(c, app_id, prof_id)
    parts = []
    if "content" in p:
        body, ctype = _wanted(p)
        if not latest or (latest["type"], _comparable(ptype, latest["body"], latest["type"])) != (
            ctype,
            _comparable(ptype, body, ctype),
        ):
            number = c.create_hosted_configuration_version(
                ApplicationId=app_id, ConfigurationProfileId=prof_id, Content=body, ContentType=ctype
            )["VersionNumber"]
            latest = {"number": number}
            parts.append(f"version {number}")
    if latest:
        done = []
        for env, env_id in envs.items():
            if _deployed(c, app_id, env_id, p["name"]) != str(latest["number"]):
                _deploy(c, app_id, env_id, prof_id, latest["number"], strategy())
                done.append(env)
        if done:
            parts.append("deployed to " + ", ".join(done))
    return ("created" if made else "updated" if parts else "unchanged"), ", ".join(parts)


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Applications by name: environments, profiles, content and deployments brought up to the seed; never deleted."""
    c = clients.client("appconfig", port)
    strategy_id: list[str] = []

    def strategy() -> str:
        if not strategy_id:
            strategy_id.append(_strategy(c))
        return strategy_id[0]

    for entry in seed.section("appconfig"):
        name = entry["name"]
        try:
            found = {a["Name"]: a for a in pages(c, "list_applications", "Items")}
            changed = name not in found
            if changed:
                args = {"Description": entry["description"]} if "description" in entry else {}
                app_id = c.create_application(Name=name, **args)["Id"]
            else:
                app_id = found[name]["Id"]
                if "description" in entry and found[name].get("Description", "") != entry["description"]:
                    c.update_application(ApplicationId=app_id, Description=entry["description"])
                    changed = True
            envs = {e["Name"]: e["Id"] for e in pages(c, "list_environments", "Items", ApplicationId=app_id)}
            for env in entry.get("environments", []):
                changed |= _ensure(
                    envs, lambda n, app_id=app_id: c.create_environment(ApplicationId=app_id, Name=n), env
                )
            wanted = {e: envs[e] for e in entry.get("environments", [])}
            items = pages(c, "list_configuration_profiles", "Items", ApplicationId=app_id)
            profs = {x["Name"]: x["Id"] for x in items}
            types = {x["Name"]: x.get("Type", FREEFORM) for x in items}
        except Exception as exc:
            report.add("appconfig application", name, "failed", clients.describe_error(exc))
            continue
        if not entry.get("profiles"):
            report.add("appconfig application", name, "updated" if changed else "unchanged")
        for p in entry.get("profiles", []):
            try:
                if p["name"] in types and types[p["name"]] != p.get("type", FREEFORM):
                    raise AppConfigError(
                        f"the profile's type is {types[p['name']]}; AppConfig can't change it, use another profile name"
                    )
                result, detail = _apply_profile(c, app_id, wanted, profs, p, strategy)
                report.add("appconfig profile", f"{name}/{p['name']}", result, detail)
            except Exception as exc:
                report.add("appconfig profile", f"{name}/{p['name']}", "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> tuple[list[dict[str, Any]], int]:
    """``appconfig`` for the applications of ``c`` (hosted profiles only), and how many profiles had content."""
    out, copied = [], 0
    for a in pages(c, "list_applications", "Items"):
        entry: dict[str, Any] = {"name": a["Name"]}
        if a.get("Description"):
            entry["description"] = a["Description"]
        envs = sorted(pages(c, "list_environments", "Items", "Name", ApplicationId=a["Id"]))
        if envs:
            entry["environments"] = envs
        profiles = []
        for pr in pages(c, "list_configuration_profiles", "Items", ApplicationId=a["Id"]):
            label = f"{a['Name']}/{pr['Name']}"
            if pr.get("LocationUri") != "hosted":
                notes.append(f"appconfig profile {label}: left out (its configuration isn't hosted by AppConfig)")
                continue
            profile: dict[str, Any] = {"name": pr["Name"]}
            if pr.get("Type") and pr["Type"] != FREEFORM:
                profile["type"] = pr["Type"]
            latest = _latest(c, a["Id"], pr["Id"])
            if latest:
                try:
                    text = latest["body"].decode()
                except UnicodeDecodeError:
                    notes.append(f"appconfig profile {label}: content left out (not text)")
                else:
                    copied += 1
                    profile["content"] = text
                    if latest["type"] == JSON:
                        try:
                            parsed = _stamped(json.loads(text)) if pr.get("Type") == FLAGS else json.loads(text)
                            if isinstance(parsed, dict):
                                profile["content"] = parsed
                        except ValueError:
                            pass
                    if latest["type"] != (JSON if isinstance(profile["content"], dict) else TEXT):
                        profile["content_type"] = latest["type"]
            profiles.append(profile)
        if profiles:
            entry["profiles"] = profiles
        out.append(entry)
    return out, copied


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("appconfig", port), opts.notes)[0]


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``appconfig`` of a real account (read-only): hosted profiles only, with their content."""
    out, copied = _entries(realaccount.client(sess, "appconfig"), opts.notes)
    if copied:
        opts.notes.append(f"{copied} AppConfig profile(s) copied with their content: check it holds no secrets")
    return out


# --------------------------------------------------------------------------- the data plane


def read(c: Any, application: str, environment: str, profile: str) -> ConfigOut:
    """What the app receives (``c``: an ``appconfigdata`` client); the names or ids of the three."""
    try:
        token = c.start_configuration_session(
            ApplicationIdentifier=application,
            EnvironmentIdentifier=environment,
            ConfigurationProfileIdentifier=profile,
        )["InitialConfigurationToken"]
        got = c.get_latest_configuration(ConfigurationToken=token)
    except client_error() as exc:
        if not is_error(exc, "ResourceNotFound", "BadRequest"):
            raise
        raise AppConfigError(
            f"Nothing to read for {application}/{environment}/{profile}: it isn't deployed yet, or a name is wrong.",
            "Check the names with 'awsemu appconfig ls'; 'awsemu seed apply' deploys the profiles of a seed.",
        ) from exc
    ctype = got.get("ContentType", "")
    text = got["Configuration"].read().decode(errors="replace")
    content: Any = text
    if "json" in ctype:
        try:
            content = json.loads(text)
        except ValueError:
            pass
    return ConfigOut(application, environment, profile, ctype, content)


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    return []  # the control plane is free; the data plane (appconfigdata) is priced in cost.OTHER


SERVICE = Service(
    name="appconfig",
    label="AppConfig applications",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("appconfig app", names),
    completions={"appconfig-app": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="appconfig",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
