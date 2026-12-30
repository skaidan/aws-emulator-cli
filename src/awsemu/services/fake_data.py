"""Fake data generation for seeds (v0.19).

Generate realistic fake data for DynamoDB tables, S3 buckets, SQS queues and
other resources, from a JSON schema that describes field names and types.
"""

from __future__ import annotations

import json
import random
import string
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .. import errors


# --------------------------------------------------------------------------- field generators


def _random_string(length: int = 10) -> str:
    return "".join(random.choice(string.ascii_letters + string.digits) for _ in range(length))


def _random_email() -> str:
    return f"{_random_string(8)}@{_random_string(6)}.com"


def _random_url() -> str:
    return f"https://{_random_string(8)}.com/{_random_string(6)}"


def _random_phone() -> str:
    return f"+1-{_random_string(3)}-{_random_string(3)}-{_random_string(4)}"


def _random_address() -> dict[str, str]:
    return {
        "street": f"{random.randint(1, 9999)} {_random_string(10)} St",
        "city": _random_string(8),
        "state": "".join(random.choice(string.ascii_uppercase) for _ in range(2)),
        "zip": f"{random.randint(10000, 99999)}",
        "country": random.choice(["US", "CA", "GB", "DE", "FR"]),
    }


GENERATORS: dict[str, Any] = {
    "string": lambda: _random_string(),
    "text": lambda: " ".join(_random_string(6) for _ in range(random.randint(3, 12))),
    "email": _random_email,
    "url": _random_url,
    "phone": _random_phone,
    "integer": lambda: random.randint(0, 1000000),
    "decimal": lambda: round(random.uniform(0, 10000), 2),
    "boolean": lambda: random.choice([True, False]),
    "datetime": lambda: (
        datetime.now() - timedelta(days=random.randint(0, 365))
    ).isoformat(),
    "uuid": lambda: str(uuid.uuid4()),
    "json": lambda: {"key": _random_string(), "value": random.randint(0, 100)},
    "list": lambda: [_random_string(6) for _ in range(random.randint(1, 5))],
    "map": lambda: {f"key{i}": _random_string(6) for i in range(random.randint(1, 4))},
    "address": _random_address,
}


def generate_row(schema: dict[str, str]) -> dict[str, Any]:
    """Generate one row of fake data from a schema ``{field: type}``."""
    row: dict[str, Any] = {}
    for field, ftype in schema.items():
        gen = GENERATORS.get(ftype)
        if gen is None:
            raise errors.RuntimeErrorWithHint(
                f"unknown schema type '{ftype}' for field '{field}'",
                f"Supported types: {', '.join(sorted(GENERATORS))}",
            )
        row[field] = gen()
    return row


def generate_rows(schema: dict[str, str], count: int) -> list[dict[str, Any]]:
    """Generate ``count`` rows of fake data from a schema."""
    return [generate_row(schema) for _ in range(count)]


# --------------------------------------------------------------------------- schema loading


def load_schema(path: Path) -> dict[str, str]:
    """Load a schema from a JSON file: ``{"field": "type", ...}``."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise errors.RuntimeErrorWithHint(
            "schema must be a JSON object mapping field names to types",
            f'Example: {{"id": "uuid", "name": "string", "age": "integer"}}',
        )
    for field, ftype in data.items():
        if not isinstance(ftype, str):
            raise errors.RuntimeErrorWithHint(
                f"schema field '{field}' must be a string type, got {type(ftype).__name__}",
                f'Example: {{"id": "uuid", "name": "string"}}',
            )
        if ftype not in GENERATORS:
            raise errors.RuntimeErrorWithHint(
                f"unknown schema type '{ftype}' for field '{field}'",
                f"Supported types: {', '.join(sorted(GENERATORS))}",
            )
    return data


# --------------------------------------------------------------------------- seed section generation


def dynamodb_section_from_rows(table_name: str, rows: list[dict[str, Any]], pk: str) -> dict[str, Any]:
    """Build a ``tables`` seed section entry from generated rows."""
    items = []
    for row in rows:
        item: dict[str, Any] = {}
        for k, v in row.items():
            if isinstance(v, bool):
                item[k] = {"BOOL": v}
            elif isinstance(v, int):
                item[k] = {"N": str(v)}
            elif isinstance(v, float):
                item[k] = {"N": str(v)}
            elif isinstance(v, str):
                item[k] = {"S": v}
            elif isinstance(v, list):
                item[k] = {"L": [{"S": x} if isinstance(x, str) else {"N": str(x)} for x in v]}
            elif isinstance(v, dict):
                item[k] = {"M": {sk: {"S": sv} for sk, sv in v.items()}}
            else:
                item[k] = {"S": str(v)}
        items.append(item)
    return {"name": table_name, "pk": pk, "items": items}


def s3_section_from_rows(bucket_name: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a ``buckets`` seed section entry from generated rows."""
    objects = []
    for i, row in enumerate(rows):
        objects.append(
            {
                "key": f"object-{i:04d}.json",
                "content": json.dumps(row),
                "content_type": "application/json",
            }
        )
    return {"name": bucket_name, "objects": objects}


def sqs_section_from_rows(queue_name: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a ``queues`` seed section entry from generated rows."""
    messages = []
    for i, row in enumerate(rows):
        messages.append({"body": json.dumps(row)})
    return {"name": queue_name, "messages": messages}


def generate_seed_section(
    section_type: str, name: str, rows: list[dict[str, Any]], pk: str | None = None
) -> dict[str, Any]:
    """Build a seed section entry from generated rows."""
    if section_type == "tables":
        if not pk:
            raise errors.RuntimeErrorWithHint(
                "table seed section needs --pk (the partition key name)",
                'Example: --pk id',
            )
        return dynamodb_section_from_rows(name, rows, pk)
    if section_type == "buckets":
        return s3_section_from_rows(name, rows)
    if section_type == "queues":
        return sqs_section_from_rows(name, rows)
    raise errors.RuntimeErrorWithHint(
        f"unknown seed section type '{section_type}'",
        "Supported types: tables, buckets, queues",
    )
