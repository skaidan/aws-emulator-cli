"""Masking secrets and credentials in requests and responses before they're stored.

Used by the proxy's ``--bodies`` log (and what is built from it, like HAR files).
What's masked, with ``***`` (``%2A%2A%2A`` once form-encoded):

* headers: ``Authorization``, ``X-Amz-Security-Token``, ``Cookie``/``Set-Cookie``;
* query parameters of presigned URLs: ``X-Amz-Signature``, ``X-Amz-Credential``,
  ``X-Amz-Security-Token``, ``Signature``, ``AWSAccessKeyId``;
* in JSON, form (query protocol) and XML bodies, the values of keys that hold secrets:
  any name with ``secret``, ``password``, ``token``, ``credential``, ``privatekey`` or
  ``accesskey`` in it (``SecretString``, ``Password``, ``SessionToken``…), except names
  that only point at one (``SecretId``, ``SecretArn``, ``AccessKeyId``) and pagination tokens
  (``NextToken``, ``ContinuationToken``). Namespaced and attributed XML tags count too;
* the ``Value`` of an SSM ``SecureString`` parameter.

Values that merely look like secrets under other names (an environment variable called
``DB_URL``, a DynamoDB attribute called ``pwd``) aren't recognised.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

MASK = "***"
SENSITIVE_HEADERS = {"authorization", "x-amz-security-token", "cookie", "set-cookie", "proxy-authorization"}
SENSITIVE_QUERY = {"x-amz-signature", "x-amz-credential", "x-amz-security-token", "signature", "awsaccesskeyid"}
SECRET_RE = re.compile(r"secret|passw(or)?d|token|credential|private_?key|access_?key", re.IGNORECASE)
# A name is exempt when what follows its last secret word is a non-secret suffix (SecretId, SecretRotationRules,
# TokenDuration, AccessKeyId); a name ending in the secret word is masked unless it's a pagination/idempotency token.
NOT_SECRET_SUFFIX_RE = re.compile(
    r"(id|ids|arn|arns|name|names|type|types|policy|count|length|version|versionid|stage|stages|"
    r"rotation\w*|marker|duration\w*|expir\w*)$",
    re.IGNORECASE,
)
NOT_SECRET_NAME_RE = re.compile(
    r"(next|continuation|pagination|client|clientrequest|idempotency|start)token", re.IGNORECASE
)
XML_TAG_RE = re.compile(
    r"<(?P<tag>(?:[A-Za-z_][\w.\-]*:)?[A-Za-z_][\w.\-]*)(?P<attrs>\s[^<>]*)?>(?P<value><!\[CDATA\[.*?\]\]>|[^<]*)</(?P=tag)\s*>",
    re.DOTALL,
)


def sensitive_key(key: str) -> bool:
    name = key.rsplit(".", 1)[-1]  # form keys like Attributes.1.Value
    words = list(SECRET_RE.finditer(name))
    if not words:
        return False
    suffix = name[words[-1].end() :]
    return not (NOT_SECRET_SUFFIX_RE.search(suffix) if suffix else NOT_SECRET_NAME_RE.fullmatch(name))


def headers(items: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(k, MASK if k.lower() in SENSITIVE_HEADERS else v) for k, v in items]


def url(path: str) -> str:
    """A path (or URL) with the signature and credential query parameters masked."""
    try:
        parts = urlsplit(path)
    except ValueError:  # not a URL we can take apart: keep what's before the query, mask all of it
        base, sep, _ = path.partition("?")
        return base + sep + MASK if sep else path
    if not parts.query:
        return path
    query = [
        (k, MASK if k.lower() in SENSITIVE_QUERY or sensitive_key(k) else v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
    ]
    return urlunsplit(parts._replace(query=urlencode(query, quote_via=quote, safe="*")))


def _json_value(value: Any) -> Any:
    if isinstance(value, dict):
        secure = value.get("Type") == "SecureString"  # SSM: the parameter's value is the secret
        return {
            k: MASK if isinstance(k, str) and (sensitive_key(k) or (secure and k == "Value")) else _json_value(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_json_value(v) for v in value]
    return value


def text_body(text: str, content_type: str = "") -> str:
    """A body (already decoded) with its secrets masked, in the same format."""
    stripped = text.lstrip()
    ct = content_type.lower()
    if stripped.startswith(("{", "[")) or "json" in ct:
        try:
            return json.dumps(_json_value(json.loads(text)), separators=(",", ":"))
        except RecursionError:  # JSON nested too deeply to look inside: keep none of it
            return MASK
        except ValueError:
            pass
    if stripped.startswith("<"):
        return XML_TAG_RE.sub(
            lambda m: (
                f"<{m['tag']}{m['attrs'] or ''}>{MASK}</{m['tag']}>"
                if sensitive_key(m["tag"].rsplit(":", 1)[-1])
                else m[0]
            ),
            text,
        )
    if "x-www-form-urlencoded" in ct or ("=" in text and "&" in text and " " not in text):
        pairs = parse_qsl(text, keep_blank_values=True)
        if pairs:
            return urlencode([(k, MASK if sensitive_key(k) else v) for k, v in pairs])
    return text
