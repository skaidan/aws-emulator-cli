"""AWS KMS: customer-managed keys and their aliases (never key material)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

from .. import clients
from .. import realaccount
from .. import seed as seedlib
from ..arns import Arn
from ..errors import AwsemuError, UsageError
from . import COMPLETE_MAX, Service, clean, names_snapshot, pages

if TYPE_CHECKING:
    from ..seeding import Report

AWS_ALIASES = "alias/aws/"  # aliases of AWS-managed keys
DEFAULT_SPEC = "SYMMETRIC_DEFAULT"
DEFAULT_USAGE = "ENCRYPT_DECRYPT"
DEFAULT_POLICY_SID = "Enable IAM User Permissions"  # the statement of the policy a key gets when none is given


class KmsError(AwsemuError):
    """A key couldn't be found or can't be changed to what a seed says."""


@dataclass
class KeyOut:
    """One customer-managed key in ``awsemu kms ls --json``."""

    keyId: str
    aliases: list[str]
    keySpec: str
    keyUsage: str
    keyState: str
    description: str


def keys(c: Any) -> list[KeyOut]:
    """The customer-managed keys that aren't waiting to be deleted, with their aliases."""
    by_key: dict[str, list[str]] = {}
    for a in pages(c, "list_aliases", "Aliases"):
        if "TargetKeyId" in a and not a["AliasName"].startswith(AWS_ALIASES):
            by_key.setdefault(a["TargetKeyId"], []).append(a["AliasName"])
    out = []
    for k in pages(c, "list_keys", "Keys"):
        m = c.describe_key(KeyId=k["KeyId"])["KeyMetadata"]
        if m.get("KeyManager") == "AWS" or m.get("KeyState") == "PendingDeletion":
            continue
        out.append(
            KeyOut(
                m["KeyId"],
                sorted(by_key.get(m["KeyId"], [])),
                m.get("KeySpec", DEFAULT_SPEC),
                m.get("KeyUsage", DEFAULT_USAGE),
                m.get("KeyState", ""),
                m.get("Description", ""),
            )
        )
    return out


def _label(k: KeyOut) -> str:
    return k.aliases[0] if k.aliases else k.keyId


def names(c: Any) -> list[str]:
    return [_label(k) for k in keys(c)]


def details(port: int, name: str) -> Any:
    """The key's metadata (``name``: an alias or a key id) and its aliases."""
    c = clients.client("kms", port)
    meta = clean(c.describe_key(KeyId=name))["KeyMetadata"]
    return {
        "KeyMetadata": meta,
        "Aliases": [a["AliasName"] for a in pages(c, "list_aliases", "Aliases", KeyId=meta["KeyId"])],
    }


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:kms:REGION:ACCOUNT:key/ID`` or ``…:alias/NAME``."""
    if a.kind == "key" and a.rest:
        return details(port, a.rest)
    if a.kind == "alias" and a.rest:
        return details(port, "alias/" + a.rest)
    raise UsageError(f"no key or alias in {full}", "Use arn:aws:kms:REGION:ACCOUNT:key/ID or …:alias/NAME.")


def is_default_policy(policy: Any) -> bool:
    """Is this the policy a key gets when none is given (one statement, "Enable IAM User Permissions")?"""
    statements = policy.get("Statement") if isinstance(policy, dict) else None
    if isinstance(statements, dict):
        statements = [statements]
    return (
        isinstance(statements, list)
        and len(statements) == 1
        and isinstance(statements[0], dict)
        and statements[0].get("Sid") == DEFAULT_POLICY_SID
    )


def _policy(c: Any, key_id: str) -> Any:
    return json.loads(c.get_key_policy(KeyId=key_id, PolicyName="default")["Policy"])


def _apply_key(c: Any, entry: dict[str, Any], by_alias: dict[str, str]) -> str:
    """Create the key whose first alias is ``aliases[0]``, or bring the one that has it up to the seed."""
    aliases = entry["aliases"]
    spec, usage = entry.get("key_spec", DEFAULT_SPEC), entry.get("key_usage", DEFAULT_USAGE)
    key_id = by_alias.get(aliases[0])
    for alias in aliases[1:]:
        if alias in by_alias and by_alias[alias] != key_id:
            raise KmsError(f"{alias} is already an alias of another key")
    if key_id is None:
        args: dict[str, Any] = {"KeySpec": spec, "KeyUsage": usage}
        if "description" in entry:
            args["Description"] = entry["description"]
        if "policy" in entry:
            args["Policy"] = json.dumps(entry["policy"])
        key_id = c.create_key(**args)["KeyMetadata"]["KeyId"]
        for alias in aliases:
            c.create_alias(AliasName=alias, TargetKeyId=key_id)
            by_alias[alias] = key_id
        return "created"
    meta = c.describe_key(KeyId=key_id)["KeyMetadata"]
    if (meta.get("KeySpec"), meta.get("KeyUsage")) != (spec, usage):
        raise KmsError("KMS keys can't change key_spec/key_usage; delete the key or use another alias")
    changed = False
    if "description" in entry and meta.get("Description", "") != entry["description"]:
        c.update_key_description(KeyId=key_id, Description=entry["description"])
        changed = True
    if "policy" in entry and _policy(c, key_id) != entry["policy"]:
        c.put_key_policy(KeyId=key_id, PolicyName="default", Policy=json.dumps(entry["policy"]))
        changed = True
    for alias in aliases[1:]:
        if alias not in by_alias:
            c.create_alias(AliasName=alias, TargetKeyId=key_id)
            by_alias[alias] = key_id
            changed = True
    return "updated" if changed else "unchanged"


def _aliases(c: Any) -> dict[str, str]:
    return {a["AliasName"]: a["TargetKeyId"] for a in pages(c, "list_aliases", "Aliases") if "TargetKeyId" in a}


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Keys by their first alias; nothing is deleted, and key_spec/key_usage can't change."""
    c = clients.client("kms", port)
    by_alias: dict[str, str] | None = None
    for entry in seed.section("kms_keys"):
        name = entry["aliases"][0]
        try:
            if by_alias is None:
                by_alias = _aliases(c)
            report.add("kms key", name, _apply_key(c, entry, by_alias))
        except Exception as exc:
            report.add("kms key", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``kms_keys`` for the customer keys of ``c`` that have an alias (the others can't be named in a seed)."""
    out: list[dict[str, Any]] = []
    unnamed = 0
    for k in keys(c):
        if not k.aliases:
            unnamed += 1
            continue
        entry: dict[str, Any] = {"aliases": k.aliases}
        if k.description:
            entry["description"] = k.description
        if k.keySpec != DEFAULT_SPEC:
            entry["key_spec"] = k.keySpec
        if k.keyUsage != DEFAULT_USAGE:
            entry["key_usage"] = k.keyUsage
        policy = _policy(c, k.keyId)
        if not is_default_policy(policy):
            entry["policy"] = policy
        out.append(entry)
    if unnamed:
        notes.append(f"skipped {unnamed} KMS key(s) without an alias (a seed names a key by its alias)")
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("kms", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """``kms_keys`` of a real account (read-only): aliases, descriptions and policies, never key material."""
    out = realaccount.localize(_entries(realaccount.client(sess, "kms"), opts.notes), opts.account)
    if out:
        opts.notes.append(f"{len(out)} KMS key(s): key material isn't copied, local keys are new")
    return list(out)


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    return [("kms.request", 1)]


SERVICE = Service(
    name="kms",
    label="KMS keys",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("kms key", names),
    completions={"kms-key": lambda c, i: [a for k in keys(c) for a in k.aliases][:COMPLETE_MAX]},
    seed_section="kms_keys",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
