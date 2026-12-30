"""Seed validation: maps YAML nodes to lines and checks a parsed seed, reporting problems with line and path."""

from __future__ import annotations

import difflib
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .seed_schema import (
    ALARM_ACTIONS,
    ALARM_COMPARISONS,
    ALARM_STATISTICS,
    API_TYPES,
    CERTIFICATE_VALIDATIONS,
    RECORD_TYPES,
    COMPRESSIONS,
    APPCONFIG_TYPES,
    FIELDS,
    GLUE_FORMATS,
    KEY_TYPES,
    MAX_VECTOR_DIMENSION,
    PARAM_TYPES,
    PIPE_SOURCES,
    PIPE_TARGETS,
    SCHEDULE_TARGETS,
    SECTIONS,
    STARTING_POSITIONS,
    TAG_MUTABILITIES,
    TABLE_FORMATS,
    TARGET_KINDS,
    VECTOR_DATA_TYPES,
    VECTOR_DISTANCES,
    VERSION,
    Problem,
    Seed,
    _fmt_path,
)


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
REPOSITORY_RE = re.compile(r"^(?:[a-z0-9]+(?:[._-][a-z0-9]+)*/)*[a-z0-9]+(?:[._-][a-z0-9]+)*$")  # ECR's rule
GLUE_NAME_RE = re.compile(r"^[a-z0-9_-]{1,255}$")  # Glue keeps names in lower case
TABLE_BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")  # 3-63: lower case, digits, hyphens
VECTOR_INDEX_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")  # 3-63: lower case, digits, hyphens, dots
TABLE_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9_]{0,253}[a-z0-9])?$")  # namespaces and tables, 1-255
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _found(path: Path, *, file: bool = False) -> bool:
    """Whether the path exists (is a file); a NUL byte or an over-long name counts as not found."""
    try:
        return path.is_file() if file else path.exists()
    except (ValueError, OSError):
        return False


def _node_lines(
    node: Any, path: tuple[Any, ...] = (), out: dict[tuple[Any, ...], int] | None = None
) -> dict[tuple[Any, ...], int]:
    """Map each path (keys / indexes) to the 1-based line where its value starts."""
    import yaml  # here, not at the top: the service registry imports this module

    out = {} if out is None else out
    out.setdefault(path, node.start_mark.line + 1)
    if isinstance(node, yaml.MappingNode):
        for key_node, value_node in node.value:
            key = key_node.value
            out[path + (key,)] = key_node.start_mark.line + 1
            _node_lines(value_node, path + (key,), out)
    elif isinstance(node, yaml.SequenceNode):
        for i, item in enumerate(node.value):
            _node_lines(item, path + (i,), out)
    return out


class _V:
    def __init__(self, lines: dict[tuple[Any, ...], int]):
        self.lines = lines
        self.problems: list[Problem] = []

    def add(self, path: tuple[Any, ...], message: str) -> None:
        line = None
        for i in range(len(path), -1, -1):  # closest known line
            if path[:i] in self.lines:
                line = self.lines[path[:i]]
                break
        self.problems.append(Problem(line, _fmt_path(path), message))

    def keys(self, obj: dict[str, Any], allowed: set[str], path: tuple[Any, ...]) -> None:
        for key in obj:
            if key not in allowed:
                hint = difflib.get_close_matches(str(key), sorted(allowed), n=1)
                extra = f" (did you mean '{hint[0]}'?)" if hint else f" (allowed: {', '.join(sorted(allowed))})"
                self.add(path + (key,), f"unknown field{extra}")

    def type(
        self, obj: dict[str, Any], key: str, kinds: type | tuple[type, ...], path: tuple[Any, ...], what: str
    ) -> bool:
        if (
            key in obj
            and not isinstance(obj[key], kinds)
            or (key in obj and kinds is int and isinstance(obj[key], bool))
        ):
            self.add(path + (key,), f"must be {what}")
            return False
        return True

    def name(self, obj: dict[str, Any], path: tuple[Any, ...], seen: dict[str, tuple[Any, ...]]) -> str | None:
        name = obj.get("name")
        if not isinstance(name, str) or not name:
            self.add(path + ("name",) if "name" in obj else path, "a non-empty 'name' is required")
            return None
        if name in seen:
            self.add(path + ("name",), f"duplicate name '{name}' (also at {_fmt_path(seen[name])})")
        seen.setdefault(name, path)
        return name


def _key_spec(value: Any) -> tuple[str, str] | None:
    if not isinstance(value, str) or not value:
        return None
    name, _, kind = value.partition(":")
    kind = (kind or "S").upper()
    return (name, kind) if name and kind in KEY_TYPES else None


def _glue_name(v: _V, path: tuple[Any, ...], name: str | None) -> None:
    if name and not GLUE_NAME_RE.match(name):
        v.add(path + ("name",), "must be 1-255 characters: lowercase letters, digits, _ and - (Glue lowercases names)")


def _validate(data: Any, lines: dict[tuple[Any, ...], int], seed: Seed) -> list[Problem]:
    v = _V(lines)
    if data is None:
        return [Problem(None, "", "the file is empty")]
    if not isinstance(data, dict):
        return [Problem(1, "", "the top level must be a mapping (version, buckets, queues, ...)")]
    v.keys(data, {"version", *SECTIONS}, ())
    version = data.get("version", VERSION)
    if type(version) is not int or version != VERSION:  # (not True, not 1.0)
        v.add(("version",), f"unsupported version {data.get('version')!r} (this awsemu reads version {VERSION})")
    for section in SECTIONS:
        if section in data and data[section] is not None and not isinstance(data[section], list):
            v.add((section,), "must be a list")
            data[section] = []

    def items(section: str) -> Iterator[tuple[tuple[Any, ...], dict[str, Any]]]:
        for i, obj in enumerate(data.get(section) or []):
            path = (section, i)
            if not isinstance(obj, dict):
                v.add(path, "each entry must be a mapping with a 'name'")
                continue
            v.keys(obj, FIELDS[section], path)
            yield path, obj

    # buckets
    seen: dict[str, tuple[Any, ...]] = {}
    for path, b in items("buckets"):
        v.name(b, path, seen)
        if v.type(b, "objects", list, path, "a list"):
            for j, o in enumerate(b.get("objects") or []):
                op = path + ("objects", j)
                if not isinstance(o, dict):
                    v.add(op, "each object must be a mapping with 'key'")
                    continue
                v.keys(o, FIELDS["objects"], op)
                if not isinstance(o.get("key"), str):
                    v.add(op, "'key' is required")
                sources = [k for k in ("content", "json", "from") if k in o]
                if len(sources) != 1:
                    v.add(op, "give exactly one of 'content', 'json' or 'from'")
                v.type(o, "content", str, op, "text (use 'json' for structured data)")
                if "from" in o:
                    if not isinstance(o["from"], str):
                        v.add(op + ("from",), "must be a path")
                    elif not _found(seed.base_dir / o["from"]):
                        v.add(op + ("from",), f"'{o['from']}' not found (relative to the seed file)")

    # queues
    queue_names: dict[str, tuple[Any, ...]] = {}
    queues = list(items("queues"))
    for path, q in queues:
        name = v.name(q, path, queue_names)
        for key in ("visibility_timeout", "delay", "max_receive"):
            v.type(q, key, int, path, "a whole number")
        for key in ("fifo", "content_dedup"):
            v.type(q, key, bool, path, "true or false")
        if name and q.get("fifo") and not name.endswith(".fifo"):
            v.add(path + ("name",), "FIFO queue names must end with '.fifo'")
        if "max_receive" in q and "dlq" not in q:
            v.add(path + ("max_receive",), "only makes sense with 'dlq'")
    for path, q in queues:
        dlq = q.get("dlq")
        if dlq is not None and (not isinstance(dlq, str) or not dlq):
            v.add(path + ("dlq",), "must be a queue name")
        elif dlq is not None and dlq not in queue_names:
            seed.warnings.append(
                f"{_fmt_path(path + ('dlq',))}: '{dlq}' isn't in this seed; it must already exist when you apply it"
            )
        if dlq is not None and dlq == q.get("name"):
            v.add(path + ("dlq",), "a queue can't be its own dead-letter queue")

    # tables
    seen = {}
    for path, t in items("tables"):
        v.name(t, path, seen)
        if _key_spec(t.get("pk")) is None:
            v.add(path + ("pk",) if "pk" in t else path, "'pk' is required: NAME or NAME:S|N|B")
        if "sk" in t and _key_spec(t["sk"]) is None:
            v.add(path + ("sk",), "must be NAME or NAME:S|N|B")
        keys = [k for k in (_key_spec(t.get("pk")), _key_spec(t.get("sk"))) if k]
        if v.type(t, "items", list, path, "a list of objects"):
            for j, item in enumerate(t.get("items") or []):
                ip = path + ("items", j)
                if not isinstance(item, dict):
                    v.add(ip, "each item must be an object")
                    continue
                for key_name, kind in keys:
                    if key_name not in item:
                        v.add(ip, f"missing key attribute '{key_name}'")
                    elif kind == "N" and (
                        isinstance(item[key_name], bool) or not isinstance(item[key_name], (int, float))
                    ):
                        v.add(ip + (key_name,), "must be a number (the key type is N)")
                    elif kind == "S" and not isinstance(item[key_name], str):
                        v.add(ip + (key_name,), "must be text (the key type is S)")
        if "items_from" in t:
            if not isinstance(t["items_from"], str):
                v.add(path + ("items_from",), "must be a path")
            elif not _found(seed.base_dir / t["items_from"], file=True):
                v.add(path + ("items_from",), f"'{t['items_from']}' not found (relative to the seed file)")

    # topics
    seen = {}
    for path, tp in items("topics"):
        name = v.name(tp, path, seen)
        v.type(tp, "fifo", bool, path, "true or false")
        if name and tp.get("fifo") and not name.endswith(".fifo"):
            v.add(path + ("name",), "FIFO topic names must end with '.fifo'")
        if v.type(tp, "subscriptions", list, path, "a list"):
            for j, s in enumerate(tp.get("subscriptions") or []):
                sp = path + ("subscriptions", j)
                if not isinstance(s, dict):
                    v.add(sp, "each subscription must be a mapping")
                    continue
                v.keys(s, FIELDS["subscriptions"], sp)
                targets = [k for k in ("sqs", "lambda") if k in s]
                if len(targets) != 1:
                    v.add(sp, "give exactly one of 'sqs' or 'lambda'")
                elif targets == ["sqs"] and isinstance(s["sqs"], str) and s["sqs"] not in queue_names:
                    seed.warnings.append(
                        f"{_fmt_path(sp + ('sqs',))}: '{s['sqs']}' isn't in this "
                        "seed; it must already exist when you apply it"
                    )
                v.type(s, "raw", bool, sp, "true or false")
                v.type(s, "filter", dict, sp, "a mapping (an SNS filter policy)")

    # secrets
    seen = {}
    for path, s in items("secrets"):
        v.name(s, path, seen)
        if "value" not in s or s["value"] is None:
            v.add(path, "'value' is required (text, or a mapping/list stored as JSON)")
        elif not isinstance(s["value"], (str, dict, list, int, float, bool)):
            v.add(path + ("value",), "must be text, a mapping or a list")
        v.type(s, "description", str, path, "text")

    # parameters
    seen = {}
    for path, p in items("parameters"):
        name = v.name(p, path, seen)
        if name and name.lstrip("/").lower().startswith(("aws", "ssm")):
            v.add(path + ("name",), "parameter names can't start with 'aws' or 'ssm' (AWS rule)")
        if "value" not in p or p["value"] is None:
            v.add(path, "'value' is required")
        elif isinstance(p["value"], (dict, bool)):
            v.add(path + ("value",), "must be text, a number or a list (for StringList)")
        if "type" in p and p["type"] not in PARAM_TYPES:
            v.add(path + ("type",), f"must be one of {', '.join(PARAM_TYPES)}")
        if isinstance(p.get("value"), list) and p.get("type", "StringList") != "StringList":
            v.add(path + ("value",), "a list value needs type StringList")
        v.type(p, "description", str, path, "text")

    # streams
    stream_names: dict[str, tuple[Any, ...]] = {}
    for path, st in items("streams"):
        v.name(st, path, stream_names)
        if v.type(st, "shards", int, path, "a whole number") and "shards" in st and not 1 <= st["shards"] <= 500:
            v.add(path + ("shards",), "must be between 1 and 500")
        if (
            v.type(st, "retention_hours", int, path, "a whole number")
            and "retention_hours" in st
            and not 24 <= st["retention_hours"] <= 8760
        ):
            v.add(path + ("retention_hours",), "must be between 24 and 8760 (AWS limits)")

    def known(kind: str, name: str, where: tuple[Any, ...]) -> None:
        pools = {
            "sqs": queue_names,
            "kinesis": stream_names,
            "lambda": function_names,
            "sns": topic_names,
            "stepfunctions": machine_names,
        }
        if isinstance(name, str) and name not in pools[kind]:
            seed.warnings.append(
                f"{_fmt_path(where)}: '{name}' isn't in this seed; it must already exist when you apply it"
            )

    topic_names: dict[str, tuple[Any, ...]] = {
        t["name"]: () for t in data.get("topics") or [] if isinstance(t, dict) and isinstance(t.get("name"), str)
    }
    function_names: dict[str, tuple[Any, ...]] = {}
    machine_names: dict[str, tuple[Any, ...]] = {}

    # functions
    functions = list(items("functions"))
    for path, fn in functions:
        v.name(fn, path, function_names)
        if not isinstance(fn.get("code"), str):
            v.add(path + ("code",) if "code" in fn else path, "'code' is required: a folder, a file or a .zip")
        elif not _found(seed.base_dir / fn["code"]):
            v.add(path + ("code",), f"'{fn['code']}' not found (relative to the seed file)")
        for key in ("handler", "runtime", "description"):
            v.type(fn, key, str, path, "text")
        if v.type(fn, "env", dict, path, "a mapping of names to values") and isinstance(fn.get("env"), dict):
            for k, val in fn["env"].items():
                if isinstance(val, (dict, list)) or val is None:
                    v.add(path + ("env", k), "must be text or a number")
        if (
            v.type(fn, "timeout", int, path, "a whole number of seconds")
            and "timeout" in fn
            and not 1 <= fn["timeout"] <= 900
        ):
            v.add(path + ("timeout",), "must be between 1 and 900 seconds")
        if (
            v.type(fn, "memory", int, path, "a whole number of MB")
            and "memory" in fn
            and not 128 <= fn["memory"] <= 10240
        ):
            v.add(path + ("memory",), "must be between 128 and 10240 MB")
    for path, fn in functions:
        if v.type(fn, "triggers", list, path, "a list"):
            for j, tr in enumerate(fn.get("triggers") or []):
                tp_ = path + ("triggers", j)
                if not isinstance(tr, dict):
                    v.add(tp_, "each trigger must be a mapping")
                    continue
                v.keys(tr, FIELDS["triggers"], tp_)
                sources = [k for k in ("sqs", "kinesis") if k in tr]
                if len(sources) != 1:
                    v.add(tp_, "give exactly one of 'sqs' or 'kinesis'")
                else:
                    known(sources[0], tr[sources[0]], tp_ + (sources[0],))
                v.type(tr, "batch_size", int, tp_, "a whole number")
                v.type(tr, "enabled", bool, tp_, "true or false")
                if "starting_position" in tr:
                    if "kinesis" not in tr:
                        v.add(tp_ + ("starting_position",), "only applies to Kinesis triggers")
                    elif tr["starting_position"] not in STARTING_POSITIONS:
                        v.add(tp_ + ("starting_position",), f"must be one of {', '.join(STARTING_POSITIONS)}")

    # apis
    seen = {}
    for path, api in items("apis"):
        v.name(api, path, seen)
        given = [k for k in ("function", "openapi") if k in api]
        if len(given) != 1:
            v.add(path, "give exactly one of 'function' or 'openapi'")
        if v.type(api, "function", str, path, "a function name") and "function" in api:
            known("lambda", api["function"], path + ("function",))
        if "openapi" in api:
            if not isinstance(api["openapi"], str):
                v.add(path + ("openapi",), "must be a path (YAML or JSON)")
            elif not _found(seed.base_dir / api["openapi"], file=True):
                v.add(path + ("openapi",), f"'{api['openapi']}' not found (relative to the seed file)")
        for key in ("type", "stage"):
            v.type(api, key, str, path, "text")
            if key in api and "openapi" not in api:
                v.add(path + (key,), "only applies with 'openapi'")
        if isinstance(api.get("type"), str) and api["type"] not in API_TYPES:
            v.add(path + ("type",), f"must be one of {', '.join(API_TYPES)}")
        if "stage" in api and api.get("type", "http") != "rest":
            v.add(path + ("stage",), "only applies to type: rest (HTTP APIs get the $default stage)")

    # user pools
    seen = {}
    for path, pool in items("user_pools"):
        v.name(pool, path, seen)
        if v.type(pool, "clients", list, path, "a list of client names"):
            names: dict[str, tuple[Any, ...]] = {}
            for j, c in enumerate(pool.get("clients") or []):
                if not isinstance(c, str) or not c:
                    v.add(path + ("clients", j), "must be a client name")
                elif c in names:
                    v.add(path + ("clients", j), f"duplicate client '{c}'")
                names.setdefault(str(c), path + ("clients", j))
            if "clients" in pool and not pool["clients"]:
                v.add(path + ("clients",), "can't be empty (leave it out for one client, 'app')")
        v.type(pool, "identity_pool", bool, path, "true or false")
        if v.type(pool, "users", list, path, "a list"):
            emails: dict[str, tuple[Any, ...]] = {}
            for j, u in enumerate(pool.get("users") or []):
                up = path + ("users", j)
                if not isinstance(u, dict):
                    v.add(up, "each user must be a mapping with an 'email'")
                    continue
                v.keys(u, FIELDS["users"], up)
                email = u.get("email")
                if "email" not in u:
                    v.add(up, "'email' is required: an address like ana@example.com")
                elif not isinstance(email, str) or not EMAIL_RE.match(email):
                    v.add(up + ("email",), "must be an address like ana@example.com")
                elif email in emails:
                    v.add(up + ("email",), f"duplicate user '{email}' (also at {_fmt_path(emails[email])})")
                else:
                    emails[email] = up
                if len([k for k in ("password", "password_env") if k in u]) != 1:
                    v.add(up, "give exactly one of 'password' or 'password_env'")
                if "password" in u and (not isinstance(u["password"], str) or not u["password"]):
                    v.add(up + ("password",), "must be text")
                if "password_env" in u and (
                    not isinstance(u["password_env"], str) or not ENV_NAME_RE.match(u["password_env"])
                ):
                    v.add(up + ("password_env",), "must be an environment variable name, like SHOP_ANA_PASSWORD")
                if v.type(u, "attributes", dict, up, "a mapping of names to values"):
                    for k, val in (u.get("attributes") or {}).items():
                        if k in ("email", "email_verified"):
                            v.add(up + ("attributes", k), "set by awsemu: give the address as 'email'")
                        elif isinstance(val, (dict, list, bool)) or val is None:
                            v.add(up + ("attributes", k), "must be text or a number")

    # kms keys
    aliases_seen: dict[str, tuple[Any, ...]] = {}
    for path, kk in items("kms_keys"):
        aliases = kk.get("aliases")
        if not aliases:
            v.add(path, "'aliases' is required: a list like [alias/my-app]")
        elif not isinstance(aliases, list):
            v.add(path + ("aliases",), "must be a list of aliases")
        for j, alias in enumerate(aliases if isinstance(aliases, list) else []):
            ap = path + ("aliases", j)
            if not isinstance(alias, str) or not alias.startswith("alias/") or alias == "alias/":
                v.add(ap, "must be an alias like alias/my-app")
            elif alias.startswith("alias/aws/"):
                v.add(ap, "alias/aws/ is reserved for AWS-managed keys")
            elif alias in aliases_seen:
                v.add(ap, f"duplicate alias '{alias}' (also at {_fmt_path(aliases_seen[alias])})")
            else:
                aliases_seen[alias] = ap
        for field in ("description", "key_spec", "key_usage"):
            v.type(kk, field, str, path, "text")
        v.type(kk, "policy", dict, path, "a mapping (the key policy)")

    # acm certificates
    domains: dict[str, tuple[Any, ...]] = {}
    for path, cert in items("certificates"):
        domain = cert.get("domain")
        if not isinstance(domain, str) or not domain:
            v.add(path + ("domain",) if "domain" in cert else path, "a non-empty 'domain' is required")
        elif domain in domains:
            v.add(path + ("domain",), f"duplicate domain '{domain}' (also at {_fmt_path(domains[domain])})")
        else:
            domains[domain] = path
        if v.type(cert, "alternative_names", list, path, "a list of domain names"):
            for j, alt in enumerate(cert.get("alternative_names") or []):
                if not isinstance(alt, str) or not alt:
                    v.add(path + ("alternative_names", j), "must be a domain name")
        if "validation" in cert and cert["validation"] not in CERTIFICATE_VALIDATIONS:
            v.add(path + ("validation",), f"must be {', '.join(CERTIFICATE_VALIDATIONS)}")

    # route 53 hosted zones and their records
    zone_keys: dict[tuple[str, bool], tuple[Any, ...]] = {}
    for path, zone in items("hosted_zones"):
        name = zone.get("name")
        if not isinstance(name, str) or not name:
            v.add(path + ("name",) if "name" in zone else path, "a non-empty 'name' is required")
        else:
            zone_key = (name.lower().rstrip("."), zone.get("private") is True)
            if zone_key in zone_keys:
                v.add(path + ("name",), f"duplicate zone '{name}' (also at {_fmt_path(zone_keys[zone_key])})")
            zone_keys.setdefault(zone_key, path)
        v.type(zone, "private", bool, path, "true or false")
        v.type(zone, "vpc", str, path, "a VPC id")
        if zone.get("private") is True and not zone.get("vpc"):
            v.add(path, "a private zone needs 'vpc: VPC_ID' (Route 53 refuses it without a VPC)")
        if "vpc" in zone and zone.get("private") is not True:
            v.add(path + ("vpc",), "only a private zone has a VPC ('private: true')")
        if v.type(zone, "records", list, path, "a list"):
            for j, rec in enumerate(zone.get("records") or []):
                rp = path + ("records", j)
                if not isinstance(rec, dict):
                    v.add(rp, "each record must be a mapping with 'name', 'type' and 'values'")
                    continue
                v.keys(rec, FIELDS["records"], rp)
                if not isinstance(rec.get("name"), str) or not rec.get("name"):
                    v.add(rp + ("name",) if "name" in rec else rp, "a non-empty 'name' is required")
                if rec.get("type") not in RECORD_TYPES:
                    what = f"must be one of {', '.join(RECORD_TYPES)}"
                    v.add(
                        rp + ("type",) if "type" in rec else rp,
                        what if "type" in rec else f"'type' is required: {what}",
                    )
                if v.type(rec, "ttl", int, rp, "a whole number of seconds") and rec.get("ttl", 0) < 0:
                    v.add(rp + ("ttl",), "must not be negative")
                values = rec.get("values")
                if not isinstance(values, list) or not values or not all(isinstance(x, str) and x for x in values):
                    v.add(rp + ("values",) if "values" in rec else rp, "'values' is required: a list of texts")

    # cloudwatch metric alarms
    alarm_names: dict[str, tuple[Any, ...]] = {}
    for path, alarm in items("alarms"):
        v.name(alarm, path, alarm_names)
        for key in ("namespace", "metric"):
            if not isinstance(alarm.get(key), str) or not alarm.get(key):
                v.add(path + (key,) if key in alarm else path, f"'{key}' is required")
        v.type(alarm, "description", str, path, "text")
        if v.type(alarm, "dimensions", dict, path, "a mapping of name: value"):
            for k, val in (alarm.get("dimensions") or {}).items():
                if not isinstance(val, str):
                    v.add(path + ("dimensions", k), "must be text")
        if "statistic" in alarm and alarm["statistic"] not in ALARM_STATISTICS:
            v.add(path + ("statistic",), f"must be one of {', '.join(ALARM_STATISTICS)}")
        if alarm.get("comparison") not in ALARM_COMPARISONS:
            what = f"must be one of {', '.join(ALARM_COMPARISONS)}"
            v.add(
                path + ("comparison",) if "comparison" in alarm else path,
                what if "comparison" in alarm else f"'comparison' is required: {what}",
            )
        if v.type(alarm, "period", int, path, "a whole number of seconds"):
            period = alarm.get("period", 60)
            if period < 1 or (period >= 60 and period % 60):
                v.add(path + ("period",), "must be 1, 5, 10, 20 or 30, or a multiple of 60 (seconds)")
        if v.type(alarm, "evaluation_periods", int, path, "a whole number") and alarm.get("evaluation_periods", 1) < 1:
            v.add(path + ("evaluation_periods",), "must be at least 1")
        if "threshold" not in alarm:
            v.add(path, "'threshold' is required (a number)")
        elif isinstance(alarm["threshold"], bool) or not isinstance(alarm["threshold"], (int, float)):
            v.add(path + ("threshold",), "must be a number")
        if v.type(alarm, "actions", list, path, "a list of topic or arn"):
            for j, act in enumerate(alarm.get("actions") or []):
                ap = path + ("actions", j)
                action_kinds = [k for k in ALARM_ACTIONS if isinstance(act, dict) and k in act]
                if not isinstance(act, dict) or len(action_kinds) != 1 or len(act) != 1:
                    v.add(ap, f"give exactly one of {', '.join(ALARM_ACTIONS)}")
                elif not isinstance(act[action_kinds[0]], str) or not act[action_kinds[0]]:
                    v.add(ap + (action_kinds[0],), "must be a name (or an ARN, for 'arn')")
                elif action_kinds[0] == "topic":
                    known("sns", act["topic"], ap + ("topic",))

    # x-ray sampling rules
    rule_names: dict[str, tuple[Any, ...]] = {}
    for path, rule in items("sampling_rules"):
        v.name(rule, path, rule_names)
        if v.type(rule, "priority", int, path, "a whole number from 1 to 9999"):
            if "priority" not in rule:
                v.add(path, "'priority' is required: a whole number from 1 to 9999")
            elif not 1 <= rule["priority"] <= 9999:
                v.add(path + ("priority",), "must be from 1 to 9999")
        if "fixed_rate" not in rule:
            v.add(path, "'fixed_rate' is required: a number from 0 to 1")
        elif (
            isinstance(rule["fixed_rate"], bool)
            or not isinstance(rule["fixed_rate"], (int, float))
            or not 0 <= rule["fixed_rate"] <= 1
        ):
            v.add(path + ("fixed_rate",), "must be a number from 0 to 1")
        if v.type(rule, "reservoir_size", int, path, "a whole number") and rule.get("reservoir_size", 0) < 0:
            v.add(path + ("reservoir_size",), "must not be negative")
        for key in ("service_name", "service_type", "host", "http_method", "url_path", "resource_arn"):
            if key in rule and (not isinstance(rule[key], str) or not rule[key]):
                v.add(path + (key,), "must be text ('*' matches anything)")

    # s3 table buckets, their namespaces and tables
    table_buckets: dict[str, tuple[Any, ...]] = {}
    for path, tb in items("table_buckets"):
        name = v.name(tb, path, table_buckets)
        if name and not TABLE_BUCKET_RE.match(name):
            v.add(path + ("name",), "must be 3-63 characters: lowercase letters, digits and hyphens")
        spaces = tb.get("namespaces", [])
        if not isinstance(spaces, list):
            v.add(path + ("namespaces",), "must be a list of namespaces")
            spaces = []
        space_names: dict[str, tuple[Any, ...]] = {}
        for j, ns in enumerate(spaces):
            np_ = path + ("namespaces", j)
            if not isinstance(ns, dict):
                v.add(np_, "each namespace must be a mapping with a 'name'")
                continue
            v.keys(ns, FIELDS["namespaces"], np_)
            ns_name = v.name(ns, np_, space_names)
            if ns_name and not TABLE_NAME_RE.match(ns_name):
                v.add(np_ + ("name",), "must be lowercase letters, digits and underscores (1-255 characters)")
            found = ns.get("tables", [])
            if not isinstance(found, list):
                v.add(np_ + ("tables",), "must be a list of tables")
                found = []
            s3_table_names: dict[str, tuple[Any, ...]] = {}
            for k, table in enumerate(found):
                tbl_path = np_ + ("tables", k)
                if not isinstance(table, dict):
                    v.add(tbl_path, "each table must be a mapping with a 'name'")
                    continue
                v.keys(table, FIELDS["s3_tables"], tbl_path)
                table_name = v.name(table, tbl_path, s3_table_names)
                if table_name and not TABLE_NAME_RE.match(table_name):
                    v.add(tbl_path + ("name",), "must be lowercase letters, digits and underscores (1-255 characters)")
                if "format" in table and table["format"] not in TABLE_FORMATS:
                    v.add(tbl_path + ("format",), f"must be {', '.join(TABLE_FORMATS)}")

    # s3 vector buckets and their indexes
    vector_buckets: dict[str, tuple[Any, ...]] = {}
    for path, vb in items("vector_buckets"):
        name = v.name(vb, path, vector_buckets)
        if name and not TABLE_BUCKET_RE.match(name):
            v.add(path + ("name",), "must be 3-63 characters: lowercase letters, digits and hyphens")
        found = vb.get("indexes", [])
        if not isinstance(found, list):
            v.add(path + ("indexes",), "must be a list of indexes")
            found = []
        index_names: dict[str, tuple[Any, ...]] = {}
        for j, index in enumerate(found):
            ip = path + ("indexes", j)
            if not isinstance(index, dict):
                v.add(ip, "each index must be a mapping with a 'name' and a 'dimension'")
                continue
            v.keys(index, FIELDS["vector_indexes"], ip)
            index_name = v.name(index, ip, index_names)
            if index_name and not VECTOR_INDEX_RE.match(index_name):
                v.add(ip + ("name",), "must be 3-63 characters: lowercase letters, digits, hyphens and dots")
            if "dimension" not in index:
                v.add(ip, f"'dimension' is required: a whole number from 1 to {MAX_VECTOR_DIMENSION}")
            elif (
                not isinstance(index["dimension"], int)
                or isinstance(index["dimension"], bool)
                or not 1 <= index["dimension"] <= MAX_VECTOR_DIMENSION
            ):
                v.add(ip + ("dimension",), f"must be a whole number from 1 to {MAX_VECTOR_DIMENSION}")
            if "distance" in index and index["distance"] not in VECTOR_DISTANCES:
                v.add(ip + ("distance",), f"must be one of {', '.join(VECTOR_DISTANCES)}")
            if "data_type" in index and index["data_type"] not in VECTOR_DATA_TYPES:
                v.add(ip + ("data_type",), f"must be {', '.join(VECTOR_DATA_TYPES)}")

    # ecr repositories
    repository_names: dict[str, tuple[Any, ...]] = {}
    for path, repo in items("repositories"):
        name = v.name(repo, path, repository_names)
        if name and not (2 <= len(name) <= 256 and REPOSITORY_RE.match(name)):
            v.add(
                path + ("name",), "must be 2-256 characters: lowercase letters, digits and . _ - (and / between parts)"
            )
        v.type(repo, "scan_on_push", bool, path, "true or false")
        if "tag_mutability" in repo and repo["tag_mutability"] not in TAG_MUTABILITIES:
            v.add(path + ("tag_mutability",), f"must be one of {', '.join(TAG_MUTABILITIES)}")
        v.type(repo, "lifecycle_policy", dict, path, "a mapping (the lifecycle policy)")

    # glue databases and their tables
    glue_names: dict[str, tuple[Any, ...]] = {}
    for path, db in items("glue_databases"):
        _glue_name(v, path, v.name(db, path, glue_names))
        v.type(db, "description", str, path, "text")
        found = db.get("tables", [])
        if not isinstance(found, list):
            v.add(path + ("tables",), "must be a list of tables")
            found = []
        table_names: dict[str, tuple[Any, ...]] = {}
        for j, table in enumerate(found):
            tpath = path + ("tables", j)
            if not isinstance(table, dict):
                v.add(tpath, "each table must be a mapping with a 'name'")
                continue
            v.keys(table, FIELDS["glue_tables"], tpath)
            _glue_name(v, tpath, v.name(table, tpath, table_names))
            location = table.get("location")
            if not isinstance(location, str) or not location.startswith("s3://") or len(location) <= len("s3://"):
                v.add(
                    tpath + ("location",) if "location" in table else tpath,
                    "'location' is required: s3://BUCKET/PREFIX/",
                )
            if table.get("format") not in GLUE_FORMATS:
                v.add(
                    tpath + ("format",) if "format" in table else tpath,
                    f"'format' is required: one of {', '.join(GLUE_FORMATS)}",
                )
            v.type(table, "header", bool, tpath, "true or false")
            if "header" in table and table.get("format") != "csv":
                v.add(tpath + ("header",), "only makes sense for csv")
            for key in ("columns", "partitions"):
                types = table.get(key)
                if key == "columns" and not types:
                    v.add(tpath + (key,) if key in table else tpath, "'columns' is required: a mapping of name to type")
                elif types is not None and not isinstance(types, dict):
                    v.add(tpath + (key,), "must be a mapping of name to type")
                else:
                    for col, kind in (types or {}).items():
                        if not isinstance(col, str) or not col or not isinstance(kind, str) or not kind.strip():
                            v.add(tpath + (key, col), "must be a column name and its type: {id: string}")

    # ses identities
    identity_names: dict[str, tuple[Any, ...]] = {}
    for path, ident in items("email_identities"):
        name = v.name(ident, path, identity_names)
        if name and not (EMAIL_RE.match(name) if "@" in name else "." in name and " " not in name):
            v.add(path + ("name",), "must be an email address (me@example.com) or a domain (example.com)")

    # appconfig applications
    app_names: dict[str, tuple[Any, ...]] = {}
    for path, app in items("appconfig"):
        v.name(app, path, app_names)
        v.type(app, "description", str, path, "text")
        envs = app.get("environments", [])
        if not isinstance(envs, list):
            v.add(path + ("environments",), "must be a list of environment names")
            envs = []
        env_seen: dict[str, tuple[Any, ...]] = {}
        for j, env in enumerate(envs):
            if not isinstance(env, str) or not env:
                v.add(path + ("environments", j), "must be an environment name")
            elif env in env_seen:
                v.add(path + ("environments", j), f"duplicate environment '{env}' (also at {_fmt_path(env_seen[env])})")
            else:
                env_seen[env] = path + ("environments", j)
        profiles = app.get("profiles", [])
        if not isinstance(profiles, list):
            v.add(path + ("profiles",), "must be a list of profiles")
            profiles = []
        prof_seen: dict[str, tuple[Any, ...]] = {}
        for j, prof in enumerate(profiles):
            pp = path + ("profiles", j)
            if not isinstance(prof, dict):
                v.add(pp, "each profile must be a mapping with a 'name'")
                continue
            v.keys(prof, FIELDS["profiles"], pp)
            v.name(prof, pp, prof_seen)
            if prof.get("type", APPCONFIG_TYPES[0]) not in APPCONFIG_TYPES:
                v.add(pp + ("type",), f"must be one of {', '.join(APPCONFIG_TYPES)}")
            if "content" in prof and not isinstance(prof["content"], (dict, str)):
                v.add(pp + ("content",), "must be a mapping (sent as JSON) or text")
            v.type(prof, "content_type", str, pp, "a content type like application/json")

    # state machines
    for path, sm in items("state_machines"):
        v.name(sm, path, machine_names)
        definition = sm.get("definition")
        if definition is None:
            v.add(path, "'definition' is required: a file (.json/.yaml) or the definition itself")
        elif isinstance(definition, str):
            if not _found(seed.base_dir / definition, file=True):
                v.add(path + ("definition",), f"'{definition}' not found (relative to the seed file)")
        elif not isinstance(definition, dict) or "States" not in definition or "StartAt" not in definition:
            v.add(path + ("definition",), "an inline definition needs 'StartAt' and 'States'")
        v.type(sm, "express", bool, path, "true or false")

    # rules
    seen = {}
    for path, r in items("rules"):
        v.name(r, path, seen)
        has = [k for k in ("pattern", "schedule") if k in r]
        if len(has) != 1:
            v.add(path, "give exactly one of 'pattern' or 'schedule'")
        v.type(r, "pattern", dict, path, "a mapping (an EventBridge event pattern)")
        v.type(r, "schedule", str, path, "text, like 'rate(5 minutes)' or 'cron(0 12 * * ? *)'")
        if isinstance(r.get("schedule"), str) and not r["schedule"].startswith(("rate(", "cron(")):
            v.add(path + ("schedule",), "must look like 'rate(5 minutes)' or 'cron(0 12 * * ? *)'")
        for key in ("bus", "description"):
            v.type(r, key, str, path, "text")
        v.type(r, "enabled", bool, path, "true or false")
        if v.type(r, "targets", list, path, "a list"):
            for j, t in enumerate(r.get("targets") or []):
                tp_ = path + ("targets", j)
                if not isinstance(t, dict):
                    v.add(tp_, "each target must be a mapping")
                    continue
                v.keys(t, FIELDS["targets"], tp_)
                kinds = [k for k in TARGET_KINDS if k in t]
                if len(kinds) != 1:
                    v.add(tp_, f"give exactly one of {', '.join(TARGET_KINDS)}")
                else:
                    known(kinds[0], t[kinds[0]], tp_ + (kinds[0],))
            if len(r.get("targets") or []) > 5:
                v.add(path + ("targets",), "a rule can have at most 5 targets (AWS limit)")

    # schedules and pipes: each end is one of a few kinds, a name or an ARN
    pool_of = {"queue": "sqs", "stream": "kinesis", "function": "lambda", "topic": "sns"}

    def end(entry: dict[str, Any], field: str, kinds: tuple[str, ...], path: tuple[Any, ...]) -> None:
        where = path + (field,)
        value = entry.get(field)
        if not isinstance(value, dict):
            v.add(where if field in entry else path, f"'{field}' is required: a mapping with one of {', '.join(kinds)}")
            return
        v.keys(value, set(kinds), where)
        given = [k for k in kinds if k in value]
        if len(given) != 1:
            v.add(where, f"give exactly one of {', '.join(kinds)}")
        elif not isinstance(value[given[0]], str) or not value[given[0]]:
            v.add(where + (given[0],), "must be a name (or an ARN, for 'arn')")
        elif given[0] in pool_of:
            known(pool_of[given[0]], value[given[0]], where + (given[0],))

    scheduled: dict[tuple[str, str], tuple[Any, ...]] = {}
    for path, sch in items("schedules"):
        name = v.name(sch, path, {})
        for key in ("group", "timezone", "description", "role"):
            v.type(sch, key, str, path, "text")
        v.type(sch, "enabled", bool, path, "true or false")
        expr = sch.get("expression")
        looks = "like 'rate(5 minutes)', 'cron(0 12 * * ? *)' or 'at(2030-01-01T09:00:00)'"
        if expr is None:
            v.add(path, f"'expression' is required: {looks}")
        elif not isinstance(expr, str) or not (expr.startswith(("rate(", "cron(", "at(")) and expr.endswith(")")):
            v.add(path + ("expression",), f"must look {looks}")
        if "input" in sch and not isinstance(sch["input"], (dict, str)):
            v.add(path + ("input",), "must be text or a mapping (it is sent as JSON)")
        end(sch, "target", SCHEDULE_TARGETS, path)
        group = sch.get("group", "default")
        if name and isinstance(group, str):
            if (group, name) in scheduled:
                v.add(path + ("name",), f"duplicate schedule '{name}' (also at {_fmt_path(scheduled[(group, name)])})")
            scheduled.setdefault((group, name), path)

    seen = {}
    for path, pipe in items("pipes"):
        v.name(pipe, path, seen)
        for key in ("description", "role"):
            v.type(pipe, key, str, path, "text")
        v.type(pipe, "enabled", bool, path, "true or false")
        v.type(pipe, "filter", dict, path, "a mapping (an EventBridge event pattern)")
        end(pipe, "source", PIPE_SOURCES, path)
        end(pipe, "target", PIPE_TARGETS, path)

    # delivery streams: an S3 destination and, optionally, a Kinesis stream as the source
    delivery_names: dict[str, tuple[Any, ...]] = {}
    bucket_names = {
        b["name"] for b in data.get("buckets") or [] if isinstance(b, dict) and isinstance(b.get("name"), str)
    }
    for path, ds in items("delivery_streams"):
        v.name(ds, path, delivery_names)
        v.type(ds, "role", str, path, "text")
        if "source" in ds:
            end(ds, "source", ("stream", "arn"), path)
        s3, where = ds.get("s3"), path + ("s3",)
        if not isinstance(s3, dict):
            v.add(where if "s3" in ds else path, "'s3' is required: a mapping with at least a 'bucket'")
            continue
        v.keys(s3, FIELDS["delivery_s3"], where)
        bucket = s3.get("bucket")
        if not isinstance(bucket, str) or not bucket:
            v.add(where + ("bucket",) if "bucket" in s3 else where, "'bucket' is required (the name of a bucket)")
        elif bucket not in bucket_names:
            where_bucket = _fmt_path(where + ("bucket",))
            seed.warnings.append(
                f"{where_bucket}: '{bucket}' isn't in this seed; it must already exist when you apply it"
            )
        v.type(s3, "prefix", str, where, "text")
        for key, low, high, what in (("buffer_seconds", 60, 900, "seconds"), ("buffer_mb", 1, 128, "MB")):
            if v.type(s3, key, int, where, "a whole number") and key in s3 and not low <= s3[key] <= high:
                v.add(where + (key,), f"must be between {low} and {high} ({what}, AWS limits)")
        if "compression" in s3 and s3["compression"] not in COMPRESSIONS:
            v.add(where + ("compression",), f"must be one of {', '.join(COMPRESSIONS)}")

    # appsync_apis
    for path, api in items("appsync_apis"):
        v.name(api, path, seen)
        v.keys(api, FIELDS["appsync_apis"], path)
        if "schemas" in api and not isinstance(api["schemas"], list):
            v.add(path + ("schemas",), "must be a list")
        if "resolvers" in api and not isinstance(api["resolvers"], list):
            v.add(path + ("resolvers",), "must be a list")
        if "datasources" in api and not isinstance(api["datasources"], list):
            v.add(path + ("datasources",), "must be a list")

    # opensearch_domains
    for path, d in items("opensearch_domains"):
        v.name(d, path, seen)
        v.keys(d, FIELDS["opensearch_domains"], path)
        if "cluster_config" in d and not isinstance(d["cluster_config"], dict):
            v.add(path + ("cluster_config",), "must be a mapping")
        if "ebs_options" in d and not isinstance(d["ebs_options"], dict):
            v.add(path + ("ebs_options",), "must be a mapping")

    # msk_clusters
    for path, cl in items("msk_clusters"):
        v.name(cl, path, seen)
        v.keys(cl, FIELDS["msk_clusters"], path)
        if "broker_node_group_info" in cl and not isinstance(cl["broker_node_group_info"], dict):
            v.add(path + ("broker_node_group_info",), "must be a mapping")

    # iot_things
    for path, t in items("iot_things"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["iot_things"], path)
        if "attributes" in t and not isinstance(t["attributes"], dict):
            v.add(path + ("attributes",), "must be a mapping")

    # trails
    for path, t in items("trails"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["trails"], path)
        if "s3_bucket" in t and not isinstance(t["s3_bucket"], str):
            v.add(path + ("s3_bucket",), "must be a bucket name")
        if "sns_topic" in t and not isinstance(t["sns_topic"], str):
            v.add(path + ("sns_topic",), "must be an SNS topic name")

    # codecommit_repositories
    for path, t in items("codecommit_repositories"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["codecommit_repositories"], path)

    # eks_clusters
    for path, t in items("eks_clusters"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["eks_clusters"], path)
        if "role_arn" in t and not isinstance(t["role_arn"], str):
            v.add(path + ("role_arn",), "must be a role ARN")

    # redshift_clusters
    for path, t in items("redshift_clusters"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["redshift_clusters"], path)
        if "node_type" in t and not isinstance(t["node_type"], str):
            v.add(path + ("node_type",), "must be a node type")
        if "number_of_nodes" in t and not isinstance(t["number_of_nodes"], int):
            v.add(path + ("number_of_nodes",), "must be an integer")

    # mwaa_environments
    for path, t in items("mwaa_environments"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["mwaa_environments"], path)

    # kinesis_video_streams
    for path, t in items("kinesis_video_streams"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["kinesis_video_streams"], path)
        if "data_retention_in_hours" in t and not isinstance(t["data_retention_in_hours"], int):
            v.add(path + ("data_retention_in_hours",), "must be an integer")

    # keyspaces_keyspaces
    for path, t in items("keyspaces_keyspaces"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["keyspaces_keyspaces"], path)

    # neptune_graphs
    for path, t in items("neptune_graphs"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["neptune_graphs"], path)
        if "replication_factor" in t and not isinstance(t["replication_factor"], int):
            v.add(path + ("replication_factor",), "must be an integer")

    # memorydb_clusters
    for path, t in items("memorydb_clusters"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["memorydb_clusters"], path)
        if "num_nodes" in t and not isinstance(t["num_nodes"], int):
            v.add(path + ("num_nodes",), "must be an integer")

    # amazon_mq_brokers
    for path, t in items("amazon_mq_brokers"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["amazon_mq_brokers"], path)
        if "engine_version" in t and not isinstance(t["engine_version"], str):
            v.add(path + ("engine_version",), "must be an engine version string")
        if "host_instance_type" in t and not isinstance(t["host_instance_type"], str):
            v.add(path + ("host_instance_type",), "must be a host instance type")

    # aurora_dsql_clusters
    for path, t in items("aurora_dsql_clusters"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["aurora_dsql_clusters"], path)
        if "replica_count" in t and not isinstance(t["replica_count"], int):
            v.add(path + ("replica_count",), "must be an integer")

    # iam_access_analyzers
    for path, t in items("iam_access_analyzers"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["iam_access_analyzers"], path)
        if "type" in t and t["type"] not in ("ACCOUNT", "ORGANIZATION"):
            v.add(path + ("type",), "must be ACCOUNT or ORGANIZATION")

    # ecr_public_repositories
    for path, t in items("ecr_public_repositories"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["ecr_public_repositories"], path)

    # signer_signing_profiles
    for path, t in items("signer_signing_profiles"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["signer_signing_profiles"], path)
        if "platform" in t and not isinstance(t["platform"], str):
            v.add(path + ("platform",), "must be a string")

    # resource_explorer_indexes
    for path, t in items("resource_explorer_indexes"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["resource_explorer_indexes"], path)

    # organizations_accounts
    for path, t in items("organizations_accounts"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["organizations_accounts"], path)
        if "email" in t and not isinstance(t["email"], str):
            v.add(path + ("email",), "must be an email address")

    # iam_roles_anywhere_profiles
    for path, t in items("iam_roles_anywhere_profiles"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["iam_roles_anywhere_profiles"], path)

    # imagebuilder_pipelines
    for path, t in items("imagebuilder_pipelines"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["imagebuilder_pipelines"], path)

    # lightsail_instances
    for path, t in items("lightsail_instances"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["lightsail_instances"], path)

    # amplify_apps
    for path, t in items("amplify_apps"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["amplify_apps"], path)

    # serverless_application_repository_applications
    for path, t in items("serverless_application_repository_applications"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["serverless_application_repository_applications"], path)

    # swf_domains
    for path, t in items("swf_domains"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["swf_domains"], path)

    # location_service_place_indexes
    for path, t in items("location_service_place_indexes"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["location_service_place_indexes"], path)

    # transcribe_transcription_jobs
    for path, t in items("transcribe_transcription_jobs"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["transcribe_transcription_jobs"], path)

    # sagemaker_runtime_endpoints
    for path, t in items("sagemaker_runtime_endpoints"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["sagemaker_runtime_endpoints"], path)

    # personalize_runtime_campaigns
    for path, t in items("personalize_runtime_campaigns"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["personalize_runtime_campaigns"], path)

    # bedrock_data_automation_projects
    for path, t in items("bedrock_data_automation_projects"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["bedrock_data_automation_projects"], path)

    # bedrock_agentcore_agent_runtimes
    for path, t in items("bedrock_agentcore_agent_runtimes"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["bedrock_agentcore_agent_runtimes"], path)

    # iot_sitewise_assets
    for path, t in items("iot_sitewise_assets"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["iot_sitewise_assets"], path)

    # greengrass_v2_core_devices
    for path, t in items("greengrass_v2_core_devices"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["greengrass_v2_core_devices"], path)

    # iot_twinmaker_workspaces
    for path, t in items("iot_twinmaker_workspaces"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["iot_twinmaker_workspaces"], path)

    # eventbridge_v2_event_buses
    for path, t in items("eventbridge_v2_event_buses"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["eventbridge_v2_event_buses"], path)

    # end_user_messaging_origination_numbers
    for path, t in items("end_user_messaging_origination_numbers"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["end_user_messaging_origination_numbers"], path)

    # ec2_vpcs
    for path, t in items("ec2_vpcs"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["ec2_vpcs"], path)
        if "cidr_block" in t and not isinstance(t["cidr_block"], str):
            v.add(path + ("cidr_block",), "must be a CIDR block")
        if "instance_tenancy" in t and t["instance_tenancy"] not in ("default", "dedicated"):
            v.add(path + ("instance_tenancy",), "must be 'default' or 'dedicated'")

    # ec2_subnets
    for path, t in items("ec2_subnets"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["ec2_subnets"], path)
        if "cidr_block" in t and not isinstance(t["cidr_block"], str):
            v.add(path + ("cidr_block",), "must be a CIDR block")
        if "vpc_id" in t and not isinstance(t["vpc_id"], str):
            v.add(path + ("vpc_id",), "must be a VPC ID")

    # ec2_security_groups
    for path, t in items("ec2_security_groups"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["ec2_security_groups"], path)

    # elbv2_load_balancers
    for path, t in items("elbv2_load_balancers"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["elbv2_load_balancers"], path)

    # elbv2_target_groups
    for path, t in items("elbv2_target_groups"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["elbv2_target_groups"], path)

    # autoscaling_groups
    for path, t in items("autoscaling_groups"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["autoscaling_groups"], path)
        if "min_size" in t and not isinstance(t["min_size"], int):
            v.add(path + ("min_size",), "must be an integer")
        if "max_size" in t and not isinstance(t["max_size"], int):
            v.add(path + ("max_size",), "must be an integer")
        if "desired_capacity" in t and not isinstance(t["desired_capacity"], int):
            v.add(path + ("desired_capacity",), "must be an integer")

    # elasticbeanstalk_applications
    for path, t in items("elasticbeanstalk_applications"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["elasticbeanstalk_applications"], path)

    # elasticbeanstalk_environments
    for path, t in items("elasticbeanstalk_environments"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["elasticbeanstalk_environments"], path)

    # cloudfront_distributions
    for path, t in items("cloudfront_distributions"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["cloudfront_distributions"], path)

    # wafv2_web_acls
    for path, t in items("wafv2_web_acls"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["wafv2_web_acls"], path)

    # route53resolver_endpoints
    for path, t in items("route53resolver_endpoints"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["route53resolver_endpoints"], path)

    # route53resolver_rules
    for path, t in items("route53resolver_rules"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["route53resolver_rules"], path)

    # servicediscovery_namespaces
    for path, t in items("servicediscovery_namespaces"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["servicediscovery_namespaces"], path)

    # servicediscovery_services
    for path, t in items("servicediscovery_services"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["servicediscovery_services"], path)

    # servicediscovery_instances
    for path, t in items("servicediscovery_instances"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["servicediscovery_instances"], path)

    # codebuild_projects
    for path, t in items("codebuild_projects"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["codebuild_projects"], path)

    # codepipeline_pipelines
    for path, t in items("codepipeline_pipelines"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["codepipeline_pipelines"], path)

    # codedeploy_applications
    for path, t in items("codedeploy_applications"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["codedeploy_applications"], path)

    # codedeploy_deployment_groups
    for path, t in items("codedeploy_deployment_groups"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["codedeploy_deployment_groups"], path)

    # codeartifact_domains
    for path, t in items("codeartifact_domains"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["codeartifact_domains"], path)

    # codeartifact_repositories
    for path, t in items("codeartifact_repositories"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["codeartifact_repositories"], path)

    # codeconnections_connections
    for path, t in items("codeconnections_connections"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["codeconnections_connections"], path)

    # verifiedpermissions_policy_stores
    for path, t in items("verifiedpermissions_policy_stores"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["verifiedpermissions_policy_stores"], path)

    # verifiedpermissions_policies
    for path, t in items("verifiedpermissions_policies"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["verifiedpermissions_policies"], path)

    # acm_pca_certificate_authorities
    for path, t in items("acm_pca_certificate_authorities"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["acm_pca_certificate_authorities"], path)
        if "type" in t and t["type"] not in ("ROOT", "SUBORDINATE"):
            v.add(path + ("type",), "must be ROOT or SUBORDINATE")

    # sso_admin_instances
    for path, t in items("sso_admin_instances"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["sso_admin_instances"], path)

    # directory_service_directories
    for path, t in items("directory_service_directories"):
        v.name(t, path, seen)
        v.keys(t, FIELDS["directory_service_directories"], path)
        if "size" in t and t["size"] not in ("Small", "Large"):
            v.add(path + ("size",), "must be Small or Large")

    return v.problems
