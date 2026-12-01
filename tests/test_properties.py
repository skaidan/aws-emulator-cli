"""Property-based tests (Hypothesis) for the parsers: fault rules, durations, seeds and redaction."""

import json
import math
import string
from urllib.parse import urlencode

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from awsemu import faults, redact, seed, ui

settings.register_profile("awsemu", max_examples=100, deadline=None, suppress_health_check=[HealthCheck.too_slow])
settings.load_profile("awsemu")

# --------------------------------------------------------------------------- faults

NUM = st.integers(0, 99999).map(str)
SERVICES = st.sampled_from(["s3", "sqs", "dynamodb", "lambda", "*", "s3:GetObject", "sqs:Send*", "s3[bucket]", ""])
EFFECTS = st.one_of(
    st.sampled_from(
        ["throttle", "reset", "500", "503", "ThrottlingException", "InternalFailure:500", "latency:", "x", "²"]
    ),
    st.builds("latency:{}{}".format, NUM, st.sampled_from(["ms", "s", ""])),
    NUM,
)
MODS = st.one_of(
    st.builds("@{}%".format, NUM),
    st.builds("@{}".format, st.sampled_from(["0.5", "1.2.3", ".", "1", "0"])),
    st.builds("x{}".format, NUM),
    st.builds("for {}{}".format, NUM, st.sampled_from(["ms", "s", "m", ""])),
)
PLAUSIBLE = st.builds(
    lambda service, effects, mods, sp: service + sp + "=" + sp + ",".join(effects) + sp.join(mods),
    SERVICES,
    st.lists(EFFECTS, max_size=3),
    st.lists(MODS, max_size=3),
    st.sampled_from(["", " "]),
)


def parse_or_none(spec):
    try:
        return faults.parse(spec)
    except faults.FaultError:
        return None  # (any other exception, even a ValueError, fails the test)


@given(st.one_of(st.text(), PLAUSIBLE))
def test_fault_parse_returns_a_fault_or_fault_error(spec):
    fault = parse_or_none(spec)
    if fault is not None:
        assert fault.spec == spec.strip()
        assert 0 < fault.rate <= 1
        assert fault.times is None or fault.times >= 1
        assert fault.status is None or 400 <= fault.status <= 599
        assert 0 <= fault.latency_ms <= faults.MAX_LATENCY_MS
        assert fault.duration_s is None or 0 < fault.duration_s <= faults.MAX_FOR_S


@given(st.integers(1, 3_600_000), st.sampled_from(["latency:", "delay:", ""]))
def test_latency_in_ms(n, prefix):
    assert faults.parse(f"s3={prefix}{n}ms").latency_ms == n


@given(st.integers(1, 3600))
def test_latency_in_seconds(n):
    assert faults.parse(f"s3=latency:{n}s").latency_ms == n * 1000


@given(st.integers(1, 10_000), st.sampled_from([("ms", 0.001), ("s", 1), ("m", 60)]))
def test_for_duration(n, unit):
    name, factor = unit
    assert faults.parse(f"s3=503 for {n}{name}").duration_s == pytest.approx(n * factor)


@given(st.integers(1, 100))
def test_rate_percent_and_times(p):
    fault = faults.parse(f"s3=503@{p}%x{p}")
    assert fault.rate == pytest.approx(p / 100) and fault.times == p


@pytest.mark.parametrize(
    "spec",
    [
        "s3=latency:500",  # no unit: used to be the error code 'latency' with status 500
        "s3=Throttling:99",  # the status wasn't range-checked after a code
        "s3=503x0",  # exhausted when created
        "s3=503@1.2.3%",  # float() ValueError escaped
        "s3=503@.",
        "s3=latency:" + "9" * 400 + "ms",  # inf: OverflowError
        "s3=latency:2h",
        "s3=latency:3601s",
        "s3=503 for " + "9" * 400 + "s",
        "s3=503 for 2000000m",
        "s3=503x" + "9" * 5000,  # int() digit limit
        "s3=503x99999999999",
        "s3=Throttling:" + "9" * 5000,
        "s3=٥٠٠",  # Arabic-Indic digits
        "s3=Throttling:٥٠٠",
        "s3=503@٥٠%",
        "s3=503x٣",
        "s3=²",
        "s3=throttle\n=x",
    ],
)
def test_fault_regressions_are_rejected(spec):
    with pytest.raises(faults.FaultError):
        faults.parse(spec)


def test_code_regex_has_no_trailing_newline_hole():
    assert not faults.CODE_RE.fullmatch("Code\n")
    assert faults.parse("s3=Code:500").status == 500


# --------------------------------------------------------------------------- durations


@given(st.floats(min_value=0, allow_nan=False, allow_infinity=False))
def test_human_duration_of_finite_seconds(seconds):
    out = ui.human_duration(seconds)
    assert isinstance(out, str) and out


def test_human_duration_edges():
    assert ui.human_duration(None) == ""
    assert ui.human_duration(math.inf)  # used to raise OverflowError
    assert ui.human_duration(90) == "1m 30s"


# --------------------------------------------------------------------------- seeds

NAME = st.text(string.ascii_letters + string.digits + "-_", min_size=1, max_size=12)
# YAML can't carry control characters, surrogates or U+FEFF/U+FFFE/U+FFFF; everything else printable round-trips.
SAFE_TEXT = st.text(
    st.characters(exclude_categories=("Cs", "Cc", "Zl", "Zp", "Cn", "Co"), exclude_characters="﻿\x85  "),
    max_size=30,
)
SEEDS = st.fixed_dictionaries(
    {"version": st.just(1)},
    optional={
        "queues": st.lists(st.fixed_dictionaries({"name": NAME}), max_size=3),
        "parameters": st.lists(
            st.fixed_dictionaries({"name": NAME.map("/app/".__add__), "value": SAFE_TEXT}),  # (not 'aws...')
            max_size=3,
        ),
        "secrets": st.lists(st.fixed_dictionaries({"name": NAME, "value": SAFE_TEXT}), max_size=3),
        "tables": st.lists(
            st.builds(
                lambda name, pk, ids: {"name": name, "pk": pk, "items": [{pk: i} for i in ids]},
                NAME,
                NAME,
                st.lists(SAFE_TEXT, max_size=2),
            ),
            max_size=2,
        ),
    },
)


def unique_names(data):
    return all(len({e["name"] for e in v}) == len(v) for k, v in data.items() if k != "version")


@given(SEEDS.filter(unique_names))
def test_seed_dump_load_round_trip(data):
    assert seed.load_text(seed.dump(data)).data == data


@given(st.one_of(st.text(), st.text(alphabet="[]{}:-,#&*!|>'\"% \n\x00a1", max_size=60)))
def test_seed_load_never_crashes(text):
    try:
        loaded = seed.load_text(text)
    except seed.SeedError as exc:
        assert exc.problems
        for problem in exc.problems:
            assert problem.line is None or (isinstance(problem.line, int) and problem.line > 0)
    else:
        assert isinstance(loaded, seed.Seed)


@pytest.mark.parametrize("version", ["true", "1.0", "'1'", "2", "null"])
def test_seed_version_must_be_the_integer_1(version):
    with pytest.raises(seed.SeedError):
        seed.load_text(f"version: {version}\n")


@pytest.mark.parametrize(
    "snippet",
    [
        'buckets: [{name: b, objects: [{key: k, from: "a\\0b"}]}]',
        'buckets: [{name: b, objects: [{key: k, from: "%s"}]}]' % ("a" * 5000),
        'tables: [{name: t, pk: id, items_from: "a\\0b"}]',
        'functions: [{name: f, code: "%s"}]' % ("a/" * 3000),
        'state_machines: [{name: s, definition: "a\\0b"}]',
    ],
)
def test_odd_paths_are_validation_problems(snippet):
    with pytest.raises(seed.SeedError):
        seed.load_text("version: 1\n" + snippet)


def test_deep_nesting_is_a_seed_error_or_loads():
    for depth in (50, 5000, 100000):
        try:
            seed.load_text("version: 1\nqueues: " + "[" * depth + "]" * depth)
        except seed.SeedError:
            pass


# --------------------------------------------------------------------------- redaction

SECRET_WORDS = st.sampled_from(
    ["Secret", "Password", "Token", "Credential", "Credentials", "SecretString", "SessionToken"]
)
PREFIX = st.text(string.ascii_letters + string.digits + "_", max_size=8).map("x".__add__)  # (a valid XML name)
SENSITIVE_KEYS = st.builds(lambda p, w: p + w, PREFIX, SECRET_WORDS).filter(redact.sensitive_key)
SECRETS = st.text(string.ascii_lowercase + string.digits, min_size=8, max_size=24).map("S3CR3T".__add__)
OTHER_KEYS = st.text(string.ascii_letters, min_size=1, max_size=10).filter(lambda k: not redact.sensitive_key(k))
VALUES = st.text(string.ascii_letters + string.digits + " -_./", max_size=20)


@given(st.text())
def test_redact_never_crashes_on_text(text):
    for ct in ("", "application/json", "text/xml", "application/x-www-form-urlencoded"):
        assert isinstance(redact.text_body(text, ct), str)
    assert isinstance(redact.url(text), str)
    assert isinstance(redact.url("/p?" + text), str)


@given(st.text(max_size=200))
def test_url_is_idempotent(text):
    once = redact.url("/p?" + text)
    assert redact.url(once) == once
    once = redact.url(text)
    assert redact.url(once) == once


@given(SENSITIVE_KEYS, SECRETS, st.dictionaries(OTHER_KEYS, VALUES, max_size=3))
def test_masked_in_json_form_and_xml(key, secret, others):
    assert secret not in key
    doc = {**others, "Nested": [{key: secret}], key: secret}
    for body, ct in (
        (json.dumps(doc), "application/json"),
        (urlencode({**others, key: secret}), "application/x-www-form-urlencoded"),
        ("<Root>" + "".join(f"<{k}>{v}</{k}>" for k, v in {**others, key: secret}.items()) + "</Root>", "text/xml"),
        (f'<Root><{key} encoding="x">{secret}</{key}><ns:{key}>{secret}</ns:{key}></Root>', "text/xml"),
        (f"/p?{urlencode({key: secret})}", None),
    ):
        out = redact.url(body) if ct is None else redact.text_body(body, ct)
        assert secret not in out, (key, body)
        if ct is not None:
            assert redact.text_body(out, ct) == out, (key, ct)


@given(st.dictionaries(st.one_of(OTHER_KEYS, SENSITIVE_KEYS), VALUES, max_size=4))
def test_text_body_is_idempotent(doc):
    forms = (
        (json.dumps(doc), "application/json"),
        (urlencode(doc), "application/x-www-form-urlencoded"),
        ("<R>" + "".join(f"<{k}>{v}</{k}>" for k, v in doc.items()) + "</R>", "text/xml"),
    )
    for body, ct in forms:
        once = redact.text_body(body, ct)
        assert redact.text_body(once, ct) == once


@pytest.mark.parametrize(
    "key", ["ExpirationToken", "RotationSecret", "DurationPassword", "ExpiresToken", "RotationCredentials"]
)
def test_names_that_only_start_like_an_exemption_are_masked(key):
    assert redact.sensitive_key(key)
    assert json.loads(redact.text_body(json.dumps({key: "v"}), "application/json")) == {key: "***"}


@pytest.mark.parametrize(
    "key",
    [
        "SecretRotationRules",
        "TokenDuration",
        "SecretId",
        "AccessKeyId",
        "NextToken",
        "ClientRequestToken",
        "Expiration",
    ],
)
def test_names_that_point_at_a_secret_stay_readable(key):
    assert not redact.sensitive_key(key)


def test_xml_tags_with_attributes_or_a_namespace_are_masked():
    assert redact.text_body('<R><SecretString encoding="x">v</SecretString></R>') == (
        '<R><SecretString encoding="x">***</SecretString></R>'
    )
    assert (
        redact.text_body("<R><ns:SecretString>v</ns:SecretString></R>")
        == "<R><ns:SecretString>***</ns:SecretString></R>"
    )
    assert redact.text_body("<R><ns:SecretId>v</ns:SecretId></R>") == "<R><ns:SecretId>v</ns:SecretId></R>"


def test_deep_json_and_broken_urls_dont_crash_or_leak_a_signature():
    deep = "[" * 100000 + '{"Password": "hunter2"}' + "]" * 100000
    assert redact.text_body(deep, "application/json") == redact.MASK
    out = redact.url("http://[/b?X-Amz-Signature=abc&x=1")
    assert "abc" not in out


def test_cdata_values_are_masked():
    body = "<R><SecretString><![CDATA[s3cr<et]]></SecretString><Name><![CDATA[keep]]></Name></R>"
    assert redact.text_body(body) == "<R><SecretString>***</SecretString><Name><![CDATA[keep]]></Name></R>"
