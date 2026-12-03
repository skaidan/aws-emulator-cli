"""Seed files: a declarative description of what the emulator should contain.

The emulator keeps everything in memory and has no reset route, so a seed is
how you get the same starting data after every start or reset::

    version: 1
    buckets:
      - name: photos
        objects:
          - {key: hello.txt, content: "hello"}
          - {key: assets/, from: ./assets}        # a local folder or file
    queues:
      - {name: jobs-dlq}
      - {name: jobs, dlq: jobs-dlq, max_receive: 3}
    tables:
      - name: users
        pk: id
        items: [{id: u1, name: Ana}]
    topics:
      - name: orders
        subscriptions: [{sqs: jobs, raw: true}]
    secrets:
      - {name: db/password, value: s3cr3t}
    parameters:
      - {name: /app/db/host, value: localhost}
    kms_keys:
      - {aliases: [alias/my-app], description: App data key}   # key_spec, key_usage and policy are optional
    repositories:
      - {name: app/web, scan_on_push: true}   # tag_mutability and lifecycle_policy are optional
    certificates:
      - {domain: shop.example.com, alternative_names: [www.shop.example.com]}   # requested, DNS validation
    hosted_zones:
      - {name: shop.example.com, records: [{name: www.shop.example.com, type: A, values: [10.0.0.1]}]}
    alarms:
      - {name: slow, namespace: Shop, metric: Latency, threshold: 500, comparison: GreaterThanThreshold}
    sampling_rules:
      - {name: checkout, priority: 100, fixed_rate: 0.5, reservoir_size: 1}   # matchers default to '*'
    table_buckets:
      - {name: lake, namespaces: [{name: sales, tables: [{name: orders}]}]}   # Iceberg tables, never data
    vector_buckets:
      - {name: embeddings, indexes: [{name: docs, dimension: 384, distance: cosine}]}   # never vectors
    email_identities:
      - {name: noreply@example.com}   # or a domain: example.com
    appconfig:
      - {name: shop, environments: [dev], profiles: [{name: flags, content: {theme: dark}}]}
    streams:
      - {name: clicks, shards: 2}
    delivery_streams:
      - {name: clicks-s3, s3: {bucket: photos, prefix: clicks/}}   # source: {stream: clicks} reads a Kinesis stream
    functions:
      - name: resize
        code: ./functions/resize               # a folder, a file or a .zip
        env: {BUCKET: photos}
        triggers: [{sqs: jobs, batch_size: 10}]
    state_machines:
      - {name: order-flow, definition: ./flows/order.asl.json}
    apis:
      - {name: orders, function: resize}       # an HTTP API sending every route to the function
      - {name: legacy, openapi: ./api/legacy.yaml, type: rest}
    user_pools:
      - name: shop
        users: [{email: ana@example.com, password: "Passw0rd!x"}]   # or password_env: VAR
        identity_pool: true                    # AWS credentials for its users: awsemu cognito credentials
    rules:
      - name: orders-created
        pattern: {source: [app.orders]}        # or schedule: rate(5 minutes)
        targets: [{sqs: jobs}, {lambda: resize}]
    schedules:
      - {name: nightly, expression: "cron(0 2 * * ? *)", timezone: Europe/Madrid, target: {queue: jobs}}
    pipes:
      - {name: orders-to-fn, source: {queue: orders}, target: {function: resize}, filter: {body: {type: [order]}}}

This module and seed_validate parse and validate (no AWS calls). Errors carry the line
and the field path, e.g. ``seed.yaml:12 queues[1].dlq: unknown queue 'x'``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from .seed_schema import (  # (re-exported: ``seedlib.X`` and ``from .seed import X`` keep working)
    FIELDS as FIELDS,
    KEY_TYPES as KEY_TYPES,
    PARAM_TYPES as PARAM_TYPES,
    SECTIONS as SECTIONS,
    STARTING_POSITIONS as STARTING_POSITIONS,
    TARGET_KINDS as TARGET_KINDS,
    VERSION as VERSION,
    API_TYPES as API_TYPES,
    ExportOptions as ExportOptions,
    ImportOptions as ImportOptions,
    Problem as Problem,
    Seed as Seed,
    SeedError as SeedError,
    _fmt_path as _fmt_path,
)
from .seed_validate import _key_spec, _node_lines, _validate

# --------------------------------------------------------------------------- loading


def load_text(text: str, source: str = "seed", base_dir: Path | None = None) -> Seed:
    import yaml

    try:
        loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)(text)  # libyaml when there is one
        try:
            node = loader.get_single_node()
            data = loader.construct_document(node) if node is not None else None
        finally:
            loader.dispose()
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        line = mark.line + 1 if mark else None
        problem = getattr(exc, "problem", None) or str(exc)
        raise SeedError(source, [Problem(line, "", f"invalid YAML: {problem}")]) from exc
    lines = _node_lines(node) if node is not None else {}
    seed = Seed(data if isinstance(data, dict) else {}, base_dir or Path("."), source)
    problems = sorted(_validate(data, lines, seed), key=lambda pr: pr.line or 0)
    if problems:
        raise SeedError(source, problems)
    return seed


def load_file(path: str | Path) -> Seed:
    path = Path(path)
    if not path.is_file():
        raise SeedError(str(path), [Problem(None, "", "file not found")])
    return load_text(path.read_text(encoding="utf-8"), str(path), path.parent)


# --------------------------------------------------------------------------- helpers for apply


def read_definition(sm: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    """A state machine's definition: inline, or from a .json/.yaml file."""
    import yaml

    definition = sm["definition"]
    if isinstance(definition, dict):
        return definition
    text = (base_dir / definition).read_text(encoding="utf-8")
    return cast(dict[str, Any], yaml.safe_load(text) if definition.endswith((".yaml", ".yml")) else json.loads(text))


def read_openapi(api: dict[str, Any], base_dir: Path) -> str:
    """An API's OpenAPI file (YAML or JSON) as JSON text, the one form both API Gateway importers accept.
    The importers name the API after ``info.title``, so it's set to the seed's name."""
    import yaml

    doc = yaml.safe_load((base_dir / api["openapi"]).read_text(encoding="utf-8"))
    doc.setdefault("info", {})["title"] = api["name"]
    return json.dumps(doc)


def key_spec(value: str) -> tuple[str, str]:
    spec = _key_spec(value)
    assert spec is not None
    return spec


def secret_string(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def parameter_value(p: dict[str, Any]) -> tuple[str, str]:
    """``(value, type)`` for a parameter entry."""
    value = p["value"]
    if isinstance(value, list):
        return ",".join(str(x) for x in value), "StringList"
    return str(value), p.get("type", "String")


def object_payloads(obj: dict[str, Any], base_dir: Path) -> list[tuple[str, bytes | Path]]:
    """Expand one ``objects`` entry into ``[(key, bytes-or-file-path)]``."""
    key = obj["key"]
    if "content" in obj:
        return [(key, obj["content"].encode("utf-8"))]
    if "json" in obj:
        return [(key, json.dumps(obj["json"], ensure_ascii=False, indent=2).encode("utf-8"))]
    src = base_dir / obj["from"]
    if src.is_file():
        return [(key + src.name if key.endswith("/") else key, src)]
    prefix = key if key.endswith("/") or not key else key + "/"
    return [(prefix + p.relative_to(src).as_posix(), p) for p in sorted(src.rglob("*")) if p.is_file()]


def load_items(t: dict[str, Any], base_dir: Path) -> list[dict[str, Any]]:
    import yaml

    items = list(t.get("items") or [])
    if t.get("items_from"):
        data = yaml.safe_load((base_dir / t["items_from"]).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list) or not all(isinstance(i, dict) for i in data):
            raise SeedError(t["items_from"], [Problem(None, "", "must contain an object or a list of objects")])
        items += data
    return items


def dump(data: dict[str, Any]) -> str:
    """YAML for ``seed export``: readable, key order kept, unicode as-is."""
    import yaml

    class _Dumper(yaml.SafeDumper):  # type: ignore[misc]  # untyped third-party base class
        pass

    def str_presenter(dumper: Any, value: str) -> Any:
        style = "|" if "\n" in value else None
        return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)

    _Dumper.add_representer(str, str_presenter)
    return cast(str, yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=100))
