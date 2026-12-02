"""``awsemu ses`` and the ``email_identities`` seed section, with a fake SES client and a calls log."""

import base64
import json
from urllib.parse import urlencode

import pytest

from awsemu import proxy as px
from awsemu import seed
from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.commands import ses as cmd
from awsemu.errors import UsageError
from awsemu.seeding import Report
from awsemu.services import ses as svc
from tests.test_services import FakeClient, patch_client

STATUS = {"a@example.com": {"VerificationStatus": "Success"}, "example.com": {"VerificationStatus": "Pending"}}


def fake(**more):
    return FakeClient(
        list_identities={"Identities": ["example.com", "a@example.com"]},
        get_identity_verification_attributes=lambda Identities: {
            "VerificationAttributes": {i: STATUS[i] for i in Identities if i in STATUS}
        },
        **more,
    )


def call(f, op):
    return [kw for name, kw in f.calls if name == op]


@pytest.fixture
def ses(monkeypatch, running):
    f = fake()
    patch_client(monkeypatch, cmd, f)
    return f


# --------------------------------------------------------------------------- identities


def test_identities_table_and_json(runner, ses):
    out = runner.invoke(cli, ["ses", "identities"]).output
    assert "a@example.com" in out and "EmailAddress" in out and "Pending" in out
    data = json.loads(runner.invoke(cli, ["ses", "identities", "--json"]).output)
    assert data == [
        {"identity": "a@example.com", "type": "EmailAddress", "status": "Success"},
        {"identity": "example.com", "type": "Domain", "status": "Pending"},
    ]


def test_identities_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, FakeClient(list_identities={"Identities": []}))
    assert "No SES identities" in runner.invoke(cli, ["ses", "identities"]).output


def test_identities_are_asked_in_batches_of_100():
    names = [f"u{i}@example.com" for i in range(150)]
    f = FakeClient(
        list_identities={"Identities": names},
        get_identity_verification_attributes={"VerificationAttributes": {}},
    )
    assert len(svc.identities(f)) == 150
    assert [len(kw["Identities"]) for kw in call(f, "get_identity_verification_attributes")] == [100, 50]


def test_details_and_describe(monkeypatch):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: fake())
    assert svc.details(9297, "a@example.com") == {
        "Identity": "a@example.com",
        "Type": "EmailAddress",
        "VerificationStatus": "Success",
    }
    arn = "arn:aws:ses:us-east-1:000000000000:identity/example.com"
    assert svc.describe(parse_arn(arn), 9297, arn)["Type"] == "Domain"
    with pytest.raises(UsageError):
        svc.details(9297, "nobody@example.com")
    with pytest.raises(UsageError):
        arn = "arn:aws:ses:us-east-1:000000000000:configuration-set/x"
        svc.describe(parse_arn(arn), 9297, arn)


# --------------------------------------------------------------------------- seeds


def apply_seed(monkeypatch, tmp_path, text, f):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    report = Report()
    svc.apply(seed.load_text(text, "seed.yaml", tmp_path), 9297, report)
    return report.rows


def test_apply_creates_missing_identities_and_leaves_the_rest(monkeypatch, tmp_path):
    f = fake()
    text = "email_identities:\n  - {name: a@example.com}\n  - {name: new@example.com}\n  - {name: shop.test}\n"
    assert apply_seed(monkeypatch, tmp_path, text, f) == [
        ["ses identity", "a@example.com", "unchanged", ""],
        ["ses identity", "new@example.com", "created", ""],
        ["ses identity", "shop.test", "created", ""],
    ]
    assert call(f, "verify_email_identity") == [{"EmailAddress": "new@example.com"}]
    assert call(f, "verify_domain_identity") == [{"Domain": "shop.test"}]
    assert not [n for n, _ in f.calls if n.startswith("delete")]


def test_apply_reports_errors_and_goes_on(monkeypatch, tmp_path):
    def boom(EmailAddress):
        raise RuntimeError("nope")

    f = fake(verify_email_identity=boom)
    rows = apply_seed(monkeypatch, tmp_path, "email_identities:\n  - {name: x@example.com}\n  - {name: ok.test}\n", f)
    assert rows[0][:3] == ["ses identity", "x@example.com", "failed"] and "nope" in rows[0][3]
    assert rows[1][2] == "created"


def problems(text, tmp_path):
    with pytest.raises(seed.SeedError) as info:
        seed.load_text(text, "seed.yaml", tmp_path)
    return [p.format("seed.yaml") for p in info.value.problems]


def test_validation(tmp_path):
    text = (
        "email_identities:\n"
        "  - {size: 1}\n"
        "  - {name: 5}\n"
        "  - {name: nodot}\n"
        "  - {name: me@nodot}\n"
        "  - {name: a@example.com}\n"
        "  - {name: a@example.com}\n"
        "  - {name: example.com}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  email_identities[0].size: unknown field (allowed: name)",
        "seed.yaml:2  email_identities[0]: a non-empty 'name' is required",
        "seed.yaml:3  email_identities[1].name: a non-empty 'name' is required",
        "seed.yaml:4  email_identities[2].name: must be an email address (me@example.com) or a domain (example.com)",
        "seed.yaml:5  email_identities[3].name: must be an email address (me@example.com) or a domain (example.com)",
        "seed.yaml:7  email_identities[5].name: duplicate name 'a@example.com' (also at email_identities[4])",
    ]


def test_export_and_import(monkeypatch, tmp_path):
    from awsemu import realaccount

    monkeypatch.setattr("awsemu.clients.client", lambda service, port: fake())
    opts = seed.ExportOptions(None, None, True)  # type: ignore[arg-type]
    entries = svc.export(9297, opts)
    assert entries == [{"name": "a@example.com"}, {"name": "example.com"}]
    seed.load_text(json.dumps({"version": 1, "email_identities": entries}), "seed.json", tmp_path)

    monkeypatch.setattr(realaccount, "client", lambda sess, service: fake())
    imp = seed.ImportOptions(region="eu-west-1", account="123456789012", data={})
    assert svc.seed_import(object(), imp) == entries
    assert "2 SES identity(ies)" in imp.notes[-1]


def test_cost_only_for_sending():
    assert svc.cost({"operation": "SendEmail"}) == [("ses.email", 1)]
    assert svc.cost({"operation": "SendRawEmail"}) == [("ses.email", 1)]
    assert svc.cost({"operation": "ListIdentities"}) == []
    from awsemu import cost

    est = cost.estimate([{"service": "sesv2", "operation": "SendEmail", "status": 200}] * 1000)
    assert round(est.total, 6) == 0.1


# --------------------------------------------------------------------------- sent mail


def logged(service, operation, text, status=200, time="2026-12-02T10:00:00.000+00:00"):
    return {
        "time": time,
        "service": service,
        "operation": operation,
        "status": status,
        "request": {"body": {"size": len(text), "text": text}},
    }


def v1(subject="Hi", to=("to@x.com",), cc=(), source="a@example.com", body="Hello", **kw):
    pairs = [("Action", "SendEmail"), ("Source", source), ("Message.Subject.Data", subject)]
    pairs += [("Message.Body.Text.Data", body)]
    pairs += [(f"Destination.ToAddresses.member.{i}", a) for i, a in enumerate(to, 1)]
    pairs += [(f"Destination.CcAddresses.member.{i}", a) for i, a in enumerate(cc, 1)]
    return logged("ses", "SendEmail", urlencode(pairs), **kw)


def v2(subject="V2", to=("to@x.com",), **kw):
    req = {
        "FromEmailAddress": "a@example.com",
        "Destination": {"ToAddresses": list(to), "BccAddresses": ["hidden@x.com"]},
        "Content": {"Simple": {"Subject": {"Data": subject}, "Body": {"Html": {"Data": "<b>hi</b>"}}}},
    }
    return logged("sesv2", "SendEmail", json.dumps(req), **kw)


RAW = b"From: Ann <a@example.com>\r\nTo: x@x.com, y@x.com\r\nCc: c@x.com\r\nSubject: Raw one\r\n\r\nPlain text\r\n"


def raw_v1():
    text = urlencode([("Action", "SendRawEmail"), ("RawMessage.Data", base64.b64encode(RAW).decode())])
    return logged("ses", "SendRawEmail", text)


def raw_v2():
    req = {"Content": {"Raw": {"Data": base64.b64encode(RAW).decode()}}, "FromEmailAddress": "a@example.com"}
    return logged("sesv2", "SendEmail", json.dumps(req))


def test_parse_each_kind_of_send():
    m = svc.parse_sent(v1(cc=("c@x.com",)))
    assert (m.sender, m.to, m.cc, m.subject, m.body, m.operation) == (
        "a@example.com",
        ["to@x.com"],
        ["c@x.com"],
        "Hi",
        "Hello",
        "SendEmail",
    )
    m = svc.parse_sent(v2())
    assert (m.sender, m.to, m.bcc, m.subject, m.body) == (
        "a@example.com",
        ["to@x.com"],
        ["hidden@x.com"],
        "V2",
        "<b>hi</b>",
    )
    for m in (svc.parse_sent(raw_v1()), svc.parse_sent(raw_v2())):
        assert "a@example.com" in m.sender and m.subject == "Raw one" and m.body.strip() == "Plain text"
        assert m.to == ["x@x.com", "y@x.com"] and m.cc == ["c@x.com"]


def test_parse_ignores_what_isnt_a_sent_message():
    ok = v1()
    assert svc.parse_sent({**ok, "status": 400}) is None
    assert svc.parse_sent({**ok, "operation": "ListIdentities"}) is None
    assert svc.parse_sent({**ok, "service": "sqs"}) is None
    assert svc.parse_sent({k: v for k, v in ok.items() if k != "request"}) is None  # proxy without --bodies
    assert svc.parse_sent({**ok, "request": {"body": {"text": "x", "truncated": True}}}) is None
    assert svc.parse_sent(logged("sesv2", "SendEmail", "not json")) is None
    bad = logged("ses", "SendRawEmail", "RawMessage.Data=%21%21")
    assert svc.parse_sent(bad).subject == ""  # a body we can't read keeps the call's own fields


def test_sent_filters_by_recipient_in_to_cc_or_bcc():
    calls = [v1(to=("To@x.com",)), v1(to=("o@x.com",), cc=("cc@x.com",)), v2(to=("v2@x.com",)), {"service": "sqs"}]
    assert len(svc.sent(calls)) == 3
    assert [m.subject for m in svc.sent(calls, "to@X.com")] == ["Hi"]
    assert len(svc.sent(calls, "cc@x.com")) == 1 and len(svc.sent(calls, "hidden@x.com")) == 1
    assert svc.sent(calls, "none@x.com") == []


def write_log(isolated_home, *calls):
    files = px.ProxyFiles(9297)
    files.calls.parent.mkdir(parents=True, exist_ok=True)
    files.calls.write_text("".join(json.dumps(c) + "\n" for c in calls))


def test_sent_command(runner, isolated_home):
    write_log(isolated_home, v1(subject="Welcome"), v2(to=("other@x.com",)), v1(status=400, subject="Failed"))
    out = runner.invoke(cli, ["ses", "sent"]).output
    assert "Welcome" in out and "V2" in out and "Failed" not in out and "Hello" not in out
    assert "Hello" in runner.invoke(cli, ["ses", "sent", "--body"]).output
    out = runner.invoke(cli, ["ses", "sent", "--to", "other@x.com"]).output
    assert "V2" in out and "Welcome" not in out


def test_sent_json_and_empty(runner, isolated_home):
    assert "No mail logged" in runner.invoke(cli, ["ses", "sent"]).output
    assert json.loads(runner.invoke(cli, ["ses", "sent", "--json"]).output) == []
    write_log(isolated_home, v1())
    data = json.loads(runner.invoke(cli, ["ses", "sent", "--json"]).output)
    assert data == [
        {
            "time": "2026-12-02T10:00:00.000+00:00",
            "sender": "a@example.com",
            "to": ["to@x.com"],
            "cc": [],
            "bcc": [],
            "subject": "Hi",
            "body": "Hello",
            "operation": "SendEmail",
        }
    ]


def test_sent_follow_needs_a_proxy_then_streams(runner, isolated_home, monkeypatch):
    write_log(isolated_home, v1(subject="Old"))
    assert runner.invoke(cli, ["ses", "sent", "--follow"]).exit_code != 0
    monkeypatch.setattr(px, "need_running", lambda port: {})
    monkeypatch.setattr(
        px, "tail_calls", lambda path: iter([v1(subject="New"), {"service": "sqs"}, v2(subject="Newer")])
    )
    out = runner.invoke(cli, ["ses", "sent", "--follow", "--json"]).output.strip().splitlines()
    assert [json.loads(line)["subject"] for line in out] == ["Old", "New", "Newer"]


def test_tail_calls_yields_only_what_is_appended(tmp_path, monkeypatch):
    log = tmp_path / "calls.jsonl"
    log.write_text('{"id": 1}\n')
    sleeps = []

    def sleep(_):
        sleeps.append(1)
        if len(sleeps) == 1:
            with log.open("a") as fh:
                fh.write('{"id": 2}\nnot json\n{"id": 3}\n')
        elif len(sleeps) == 2:
            log.write_text('{"id": 4}\n')  # rotated: starts over
        else:
            raise KeyboardInterrupt

    monkeypatch.setattr(px.time, "sleep", sleep)
    got = []
    with pytest.raises(KeyboardInterrupt):
        for c in px.tail_calls(log):
            got.append(c["id"])
    assert got == [2, 3, 4]
