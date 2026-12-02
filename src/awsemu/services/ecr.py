"""Amazon ECR: private repositories (never images), and the credentials for the emulator's registry."""

from __future__ import annotations

import base64
import json
import subprocess
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..awserrors import client_error, is_error
from ..errors import RuntimeErrorWithHint, UsageError
from ..paths import InstanceFiles
from . import COMPLETE_MAX, Service, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report

DEFAULT_MUTABILITY = "MUTABLE"
USERNAME = "AWS"  # the user name of every ECR registry token
TRUST_ERRORS = ("x509", "certificate", "server gave http response")  # what docker says when it can't trust the CA


@dataclass
class RepositoryOut:
    """One repository in ``awsemu ecr ls --json``."""

    repository: str
    uri: str
    images: int
    tags: list[str]  # every tag of every image, sorted


def names(c: Any) -> list[str]:
    return [r["repositoryName"] for r in pages(c, "describe_repositories", "repositories")]


def _images(c: Any, name: str) -> list[dict[str, Any]]:
    return list(pages(c, "describe_images", "imageDetails", repositoryName=name))


def repositories(c: Any) -> list[RepositoryOut]:
    out = []
    for r in pages(c, "describe_repositories", "repositories"):
        images = _images(c, r["repositoryName"])
        tags = sorted({t for i in images for t in i.get("imageTags", [])})
        out.append(RepositoryOut(r["repositoryName"], r.get("repositoryUri", ""), len(images), tags))
    return out


def details(port: int, name: str) -> Any:
    """The repository and its images (digest, tags, size, push time)."""
    c = clients.client("ecr", port)
    repo = c.describe_repositories(repositoryNames=[name])["repositories"][0]
    return {"Repository": repo, "Images": _images(c, name)}


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:ecr:REGION:ACCOUNT:repository/NAME`` (the name may hold slashes)."""
    if a.kind == "repository" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no repository in {full}", "Use arn:aws:ecr:REGION:ACCOUNT:repository/NAME.")


def _policy(c: Any, name: str) -> Any:
    """The repository's lifecycle policy as a mapping, None when it has none."""
    try:
        return json.loads(c.get_lifecycle_policy(repositoryName=name)["lifecyclePolicyText"])
    except client_error() as exc:
        if is_error(exc, "LifecyclePolicyNotFound"):
            return None
        raise


def _scan(repo: dict[str, Any]) -> bool:
    return bool(repo.get("imageScanningConfiguration", {}).get("scanOnPush", False))


def _apply_repository(c: Any, entry: dict[str, Any]) -> str:
    name = entry["name"]
    try:
        repo = c.describe_repositories(repositoryNames=[name])["repositories"][0]
    except client_error() as exc:
        if not is_error(exc, "RepositoryNotFound"):
            raise
        c.create_repository(
            repositoryName=name,
            imageTagMutability=entry.get("tag_mutability", DEFAULT_MUTABILITY),
            imageScanningConfiguration={"scanOnPush": entry.get("scan_on_push", False)},
        )
        if "lifecycle_policy" in entry:
            c.put_lifecycle_policy(repositoryName=name, lifecyclePolicyText=json.dumps(entry["lifecycle_policy"]))
        return "created"
    changed = False
    if "scan_on_push" in entry and _scan(repo) != entry["scan_on_push"]:
        c.put_image_scanning_configuration(
            repositoryName=name, imageScanningConfiguration={"scanOnPush": entry["scan_on_push"]}
        )
        changed = True
    if "tag_mutability" in entry and repo.get("imageTagMutability", DEFAULT_MUTABILITY) != entry["tag_mutability"]:
        c.put_image_tag_mutability(repositoryName=name, imageTagMutability=entry["tag_mutability"])
        changed = True
    if "lifecycle_policy" in entry and _policy(c, name) != entry["lifecycle_policy"]:
        c.put_lifecycle_policy(repositoryName=name, lifecyclePolicyText=json.dumps(entry["lifecycle_policy"]))
        changed = True
    return "updated" if changed else "unchanged"


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Repositories by name: created, settings and lifecycle policy updated when different; never deleted."""
    c = clients.client("ecr", port)
    for entry in seed.section("repositories"):
        try:
            report.add("repository", entry["name"], _apply_repository(c, entry))
        except Exception as exc:
            report.add("repository", entry["name"], "failed", clients.describe_error(exc))


def _entries(c: Any) -> list[dict[str, Any]]:
    """``repositories`` for those of ``c``: name, non-default settings and lifecycle policy (never images)."""
    out = []
    for r in pages(c, "describe_repositories", "repositories"):
        entry: dict[str, Any] = {"name": r["repositoryName"]}
        if _scan(r):
            entry["scan_on_push"] = True
        if r.get("imageTagMutability", DEFAULT_MUTABILITY) != DEFAULT_MUTABILITY:
            entry["tag_mutability"] = r["imageTagMutability"]
        policy = _policy(c, r["repositoryName"])
        if policy is not None:
            entry["lifecycle_policy"] = policy
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("ecr", port))


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``repositories`` of a real account (read-only): settings and lifecycle policies, never images."""
    out = _entries(realaccount.client(sess, "ecr"))
    if out:
        opts.notes.append(f"{len(out)} ECR repositories: images aren't copied")
    return out


@dataclass
class Registry:
    """What ``GetAuthorizationToken`` gives: where the emulator serves its registry and the password for it."""

    host: str  # "127.0.0.1:4599", the proxy endpoint without the scheme
    username: str
    password: str


def registry(c: Any) -> Registry:
    data = c.get_authorization_token()["authorizationData"][0]
    user, _, password = base64.b64decode(data["authorizationToken"]).decode().partition(":")
    return Registry(data["proxyEndpoint"].split("://", 1)[-1].rstrip("/"), user or USERNAME, password)


def trust_steps(host: str, ca: str) -> str:
    """What to do once so Docker trusts the emulator's certificate for ``host`` (Docker reads certs.d on every use)."""
    return (
        f"sudo mkdir -p /etc/docker/certs.d/{host} && sudo cp {ca} /etc/docker/certs.d/{host}/ca.crt "
        f'(or list {host} under "insecure-registries" in /etc/docker/daemon.json and restart Docker; '
        "Docker already trusts 127.0.0.0/8 and ::1)"
    )


def login(port: int, reg: Registry) -> None:
    """``docker login`` to the emulator's registry; the password goes through stdin, never the command line."""
    cmd = ["docker", "login", "--username", reg.username, "--password-stdin", reg.host]
    try:
        done = subprocess.run(cmd, input=reg.password, capture_output=True, text=True)
    except FileNotFoundError:
        raise RuntimeErrorWithHint("docker isn't installed or isn't on the PATH", "Install Docker to log in.") from None
    if done.returncode:
        said = (done.stderr or done.stdout).strip()
        hint = (
            trust_steps(reg.host, str(InstanceFiles(port).ca)) if any(t in said.lower() for t in TRUST_ERRORS) else None
        )
        raise RuntimeErrorWithHint(f"docker login {reg.host} failed: {said}", hint)


SERVICE = Service(
    name="ecr",
    label="ECR repositories",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("repository", names),
    completions={"repository": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="repositories",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "ECR is billed by storage and transfer, which the proxy's log of API calls doesn't show"},
)
