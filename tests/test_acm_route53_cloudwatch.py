# ruff: noqa: E501  (seed snippets and expected messages are one-liners, easier to read next to each other)
"""ACM certificates, Route 53 hosted zones and CloudWatch alarms, with fakes shaped like botocore's model."""

import json
from datetime import datetime

import pytest

from awsemu import seed
from awsemu.arns import parse_arn
from awsemu.errors import RuntimeErrorWithHint, UsageError
from awsemu.seeding import Report
from awsemu.services import acm, cloudwatch, route53
from tests.test_ecr import conforms
from tests.test_services import FakeClient

WHEN = datetime(2026, 12, 2, 22, 0)
ACCOUNT = "arn:aws:{}:us-east-1:000000000000:"


class Checked(FakeClient):
    """Every answer, paged or not, is checked against botocore's model of ``service``."""

    service = ""

    def __init__(self, **responses):
        super().__init__(**responses)
        self.paged = []

    def get_paginator(self, op):
        self.paged.append(op)
        paginator = super().get_paginator(op)
        pages = paginator.paginate

        def paginate(**kw):
            self.calls.append((op, kw))
            return (conforms(self.service, op, page) for page in pages(**kw))

        paginator.paginate = paginate
        return paginator

    def __getattr__(self, op):
        call = super().__getattr__(op)
        return lambda **kwargs: conforms(self.service, op, call(**kwargs))

    def asked(self, op):
        return [kw for name, kw in self.calls if name == op]


def seed_of(text, tmp_path):
    return seed.load_text(text, "seed.yaml", tmp_path)


def apply_seed(module, monkeypatch, tmp_path, text, fake):
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: fake)
    report = Report()
    module.apply(seed_of(text, tmp_path), 9297, report)
    return report.rows


def problems(text, tmp_path):
    with pytest.raises(seed.SeedError) as info:
        seed_of(text, tmp_path)
    return [p.format("seed.yaml") for p in info.value.problems]


def import_opts(**data):
    return seed.ImportOptions(region="eu-west-1", account="123456789012", data=data)


def export_opts():
    return seed.ExportOptions(None, None, True)  # type: ignore[arg-type]


def boom(message="boom"):
    def raiser(**kw):
        raise RuntimeError(message)

    return raiser


# --------------------------------------------------------------------------- ACM


def cert_id(n):
    return f"0000000{n}-aaaa-bbbb-cccc-000000000000"


def summary(n, domain, kind="AMAZON_ISSUED", sans=()):
    return {
        "CertificateArn": f"{ACCOUNT.format('acm')}certificate/{cert_id(n)}",
        "DomainName": domain,
        "SubjectAlternativeNameSummaries": [domain, *sans],
        "Status": "FAILED" if kind == "AMAZON_ISSUED" else "ISSUED",
        "Type": kind,
        "KeyAlgorithm": "RSA-2048",
        "CreatedAt": WHEN,
    }


class Acm(Checked):
    service = "acm"

    def __init__(self, certs=(), **more):
        self.certs = list(certs)

        def request(DomainName, ValidationMethod, SubjectAlternativeNames=None):
            n = len(self.certs) + 1
            self.certs.append(summary(n, DomainName, sans=SubjectAlternativeNames or ()))
            return {"CertificateArn": self.certs[-1]["CertificateArn"]}

        def describe(CertificateArn):
            (found,) = [c for c in self.certs if c["CertificateArn"] == CertificateArn]
            return {"Certificate": {k: v for k, v in found.items() if k != "SubjectAlternativeNameSummaries"}}

        super().__init__(
            **{
                "list_certificates": lambda **kw: {"CertificateSummaryList": self.certs},
                "request_certificate": request,
                "describe_certificate": describe,
                **more,
            }
        )


def test_acm_names_use_the_id_for_a_domain_that_has_two_certificates():
    f = Acm([summary(1, "a.example.com"), summary(2, "b.example.com"), summary(3, "b.example.com")])
    assert acm.names(f) == ["a.example.com", cert_id(2), cert_id(3)]


def test_acm_details_and_describe(monkeypatch):
    f = Acm([summary(1, "a.example.com"), summary(2, "imp.example.com", "IMPORTED")])
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    assert acm.details(9297, "a.example.com")["Type"] == "AMAZON_ISSUED"
    arn = f"{ACCOUNT.format('acm')}certificate/{cert_id(2)}"
    assert acm.describe(parse_arn(arn), 9297, arn)["DomainName"] == "imp.example.com"
    with pytest.raises(RuntimeErrorWithHint, match="no certificate 'nope'"):
        acm.details(9297, "nope")
    with pytest.raises(UsageError):
        acm.describe(parse_arn(f"{ACCOUNT.format('acm')}other/x"), 9297, "x")


def test_acm_apply_requests_missing_certificates_and_leaves_the_rest(monkeypatch, tmp_path):
    f = Acm([summary(1, "old.example.com", "IMPORTED")])
    text = (
        "certificates:\n  - {domain: new.example.com, alternative_names: [www.example.com]}\n"
        "  - {domain: old.example.com}\n  - {domain: plain.example.com}\n"
    )
    rows = apply_seed(acm, monkeypatch, tmp_path, text, f)
    assert [r[:3] for r in rows] == [
        ["certificate", "new.example.com", "created"],
        ["certificate", "old.example.com", "unchanged"],
        ["certificate", "plain.example.com", "created"],
    ]
    assert f.asked("request_certificate") == [
        {"DomainName": "new.example.com", "ValidationMethod": "DNS", "SubjectAlternativeNames": ["www.example.com"]},
        {"DomainName": "plain.example.com", "ValidationMethod": "DNS"},
    ]
    assert apply_seed(acm, monkeypatch, tmp_path, text, f)[0][2] == "unchanged"  # the second run changes nothing
    assert len(f.asked("request_certificate")) == 2


def test_acm_apply_reports_a_failure_and_goes_on(monkeypatch, tmp_path):
    f = Acm(request_certificate=boom())
    rows = apply_seed(acm, monkeypatch, tmp_path, "certificates:\n  - {domain: a.com}\n  - {domain: b.com}\n", f)
    assert [r[2:] for r in rows] == [["failed", "boom"], ["failed", "boom"]]


def test_acm_validation(tmp_path):
    text = (
        "certificates:\n  - {domain: a.com}\n  - {domain: a.com, validation: EMAIL, alternative_names: [1]}\n  - {}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:3  certificates[1].domain: duplicate domain 'a.com' (also at certificates[0])",
        "seed.yaml:3  certificates[1].alternative_names[0]: must be a domain name",
        "seed.yaml:3  certificates[1].validation: must be DNS",
        "seed.yaml:4  certificates[2]: a non-empty 'domain' is required",
    ]


def test_acm_export_keeps_requested_certificates_and_never_imported_ones(monkeypatch):
    f = Acm(
        [
            summary(1, "a.example.com", sans=["www.a.example.com"]),
            summary(2, "a.example.com"),
            summary(3, "imp.example.com", "IMPORTED"),
        ]
    )
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    opts = export_opts()
    assert acm.export(9297, opts) == [{"domain": "a.example.com", "alternative_names": ["www.a.example.com"]}]
    assert opts.notes == ["1 imported ACM certificates left out: private keys are never copied"]
    assert not f.asked("describe_certificate") and not f.asked("export_certificate")


def test_acm_import_reads_a_real_account_without_keys(monkeypatch):
    from awsemu import realaccount

    f = Acm([summary(1, "a.example.com")])
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f)
    opts = import_opts()
    assert acm.seed_import(object(), opts) == [{"domain": "a.example.com"}]
    assert {op for op, _ in f.calls} == {"list_certificates"}


# --------------------------------------------------------------------------- Route 53


def zone(n, name, private=False):
    return {
        "Id": f"/hostedzone/Z{n}",
        "Name": name,
        "CallerReference": f"ref{n}",
        "Config": {"PrivateZone": private},
        "ResourceRecordSetCount": 2,
    }


def rr(name, kind, ttl, *values):
    return {"Name": name, "Type": kind, "TTL": ttl, "ResourceRecords": [{"Value": v} for v in values]}


def apex(name):
    return [
        rr(name, "NS", 172800, "ns-1.awsdns-01.org."),
        rr(name, "SOA", 900, "ns-1.awsdns-01.org. h 1 7200 900 1 86400"),
    ]


class Route53(Checked):
    service = "route53"

    def __init__(self, zones=(), records=None, vpcs=None, **more):
        self.zones = list(zones)
        self.records = {z["Id"].split("/")[-1]: list(apex(z["Name"])) for z in self.zones}
        self.records.update(records or {})
        self.vpcs = vpcs or {}

        def create(Name, CallerReference, HostedZoneConfig=None, VPC=None):
            z = zone(len(self.zones) + 1, Name.rstrip(".") + ".", bool(VPC))
            self.zones.append(z)
            self.records[z["Id"].split("/")[-1]] = apex(z["Name"])
            return {
                "HostedZone": z,
                "ChangeInfo": {"Id": "/change/C1", "Status": "PENDING", "SubmittedAt": WHEN},
            }

        def get(Id):
            return {"HostedZone": [z for z in self.zones if z["Id"].endswith(Id)][0], "VPCs": self.vpcs.get(Id, [])}

        def change(HostedZoneId, ChangeBatch):
            for c in ChangeBatch["Changes"]:
                assert c["Action"] == "UPSERT"
                new = c["ResourceRecordSet"]
                rows = self.records[HostedZoneId]
                rows[:] = [r for r in rows if (r["Name"], r["Type"]) != (new["Name"], new["Type"])] + [new]
            return {"ChangeInfo": {"Id": "/change/C2", "Status": "PENDING", "SubmittedAt": WHEN}}

        super().__init__(
            **{
                "list_hosted_zones": lambda **kw: {"HostedZones": self.zones, "IsTruncated": False, "MaxItems": "100"},
                "list_resource_record_sets": lambda HostedZoneId, **kw: {
                    "ResourceRecordSets": self.records[HostedZoneId],
                    "IsTruncated": False,
                    "MaxItems": "300",
                },
                "create_hosted_zone": create,
                "get_hosted_zone": get,
                "change_resource_record_sets": change,
                **more,
            }
        )


def test_route53_names_describe_and_details(monkeypatch):
    f = Route53(
        [zone(1, "shop.example.com."), zone(2, "dup.example.com."), zone(3, "dup.example.com.", True)],
        records={"Z1": [*apex("shop.example.com."), rr("www.shop.example.com.", "A", 60, "10.0.0.1")]},
    )
    assert route53.names(f) == ["shop.example.com", "Z2", "Z3"]
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    arn = "arn:aws:route53:::hostedzone/Z1"
    got = route53.describe(parse_arn(arn), 9297, arn)
    assert got["HostedZone"]["Name"] == "shop.example.com." and len(got["RecordSets"]) == 3
    assert "ResponseMetadata" not in got
    assert route53.details(9297, "shop.example.com")["HostedZone"]["Id"] == "/hostedzone/Z1"
    with pytest.raises(RuntimeErrorWithHint, match="no hosted zone 'nope'"):
        route53.details(9297, "nope")
    with pytest.raises(UsageError):
        route53.describe(parse_arn("arn:aws:route53:::change/C1"), 9297, "x")


def test_route53_apply_creates_zones_and_records_then_changes_nothing(monkeypatch, tmp_path):
    f = Route53()
    text = (
        "hosted_zones:\n  - name: Shop.Example.com\n    records:\n"
        "      - {name: www.shop.example.com, type: A, ttl: 60, values: [10.0.0.2, 10.0.0.1]}\n"
        "      - {name: '*.shop.example.com', type: CNAME, values: [www.shop.example.com]}\n"
        "  - {name: empty.example.com}\n"
        "  - {name: priv.example.com, private: true, vpc: vpc-1}\n"
    )
    rows = apply_seed(route53, monkeypatch, tmp_path, text, f)
    assert [r[:3] for r in rows] == [
        ["hosted zone", "Shop.Example.com", "created"],
        ["hosted zone", "empty.example.com", "created"],
        ["hosted zone", "priv.example.com", "created"],
    ]
    first, _, private = f.asked("create_hosted_zone")
    assert first["CallerReference"] == "awsemu-shop.example.com.-public"
    assert private["VPC"] == {"VPCRegion": "us-east-1", "VPCId": "vpc-1"} and private["HostedZoneConfig"] == {
        "PrivateZone": True
    }
    (batch,) = f.asked("change_resource_record_sets")[:1]
    assert [c["ResourceRecordSet"]["Name"] for c in batch["ChangeBatch"]["Changes"]] == [
        "www.shop.example.com.",
        "\\052.shop.example.com.",
    ]
    assert batch["ChangeBatch"]["Changes"][0]["ResourceRecordSet"]["TTL"] == 60
    assert batch["ChangeBatch"]["Changes"][1]["ResourceRecordSet"]["TTL"] == 300
    assert [r[2] for r in apply_seed(route53, monkeypatch, tmp_path, text, f)] == ["unchanged"] * 3
    assert len(f.asked("change_resource_record_sets")) == 1 and len(f.asked("create_hosted_zone")) == 3


def test_route53_apply_updates_only_the_records_that_differ(monkeypatch, tmp_path):
    f = Route53(
        [zone(1, "a.com.")],
        records={"Z1": [*apex("a.com."), rr("w.a.com.", "A", 300, "1.1.1.1"), rr("x.a.com.", "A", 300, "2.2.2.2")]},
    )
    text = "hosted_zones:\n  - name: a.com\n    records:\n      - {name: w.a.com, type: A, values: [1.1.1.1]}\n      - {name: x.a.com, type: A, values: [3.3.3.3]}\n"
    assert apply_seed(route53, monkeypatch, tmp_path, text, f)[0][2:] == ["updated", "2 records"]
    (batch,) = f.asked("change_resource_record_sets")
    assert [c["ResourceRecordSet"]["Name"] for c in batch["ChangeBatch"]["Changes"]] == ["x.a.com."]
    assert not f.asked("create_hosted_zone")


def test_route53_a_public_and_a_private_zone_may_share_a_name(monkeypatch, tmp_path):
    f = Route53([zone(1, "a.com.", True)])
    rows = apply_seed(route53, monkeypatch, tmp_path, "hosted_zones:\n  - {name: a.com}\n", f)
    assert rows[0][2] == "created" and len(f.zones) == 2


def test_route53_apply_reports_a_failure_and_goes_on(monkeypatch, tmp_path):
    f = Route53(create_hosted_zone=boom("zone refused"))
    rows = apply_seed(route53, monkeypatch, tmp_path, "hosted_zones:\n  - {name: a.com}\n  - {name: b.com}\n", f)
    assert [r[2:] for r in rows] == [["failed", "zone refused"]] * 2


def test_route53_validation(tmp_path):
    text = (
        "hosted_zones:\n  - {name: a.com, private: true}\n  - {name: a.com, vpc: v}\n  - {name: A.com., private: 1}\n"
        "  - {name: b.com, records: [{name: x, type: SOA, values: []}, {name: y, type: A, ttl: -1, values: [1]}, 5]}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  hosted_zones[0]: a private zone needs 'vpc: VPC_ID' (Route 53 refuses it without a VPC)",
        "seed.yaml:3  hosted_zones[1].vpc: only a private zone has a VPC ('private: true')",
        "seed.yaml:4  hosted_zones[2].name: duplicate zone 'A.com.' (also at hosted_zones[1])",
        "seed.yaml:4  hosted_zones[2].private: must be true or false",
        "seed.yaml:5  hosted_zones[3].records[0].type: must be one of A, AAAA, CAA, CNAME, MX, NAPTR, NS, PTR, SPF, SRV, TXT",
        "seed.yaml:5  hosted_zones[3].records[0].values: 'values' is required: a list of texts",
        "seed.yaml:5  hosted_zones[3].records[1].ttl: must not be negative",
        "seed.yaml:5  hosted_zones[3].records[1].values: 'values' is required: a list of texts",
        "seed.yaml:5  hosted_zones[3].records[2]: each record must be a mapping with 'name', 'type' and 'values'",
    ]


def test_route53_export_round_trips_and_skips_the_apex_and_aliases(monkeypatch, tmp_path):
    alias = {
        "Name": "al.a.com.",
        "Type": "A",
        "AliasTarget": {"HostedZoneId": "Z1", "DNSName": "w.a.com.", "EvaluateTargetHealth": False},
    }
    f = Route53(
        [zone(1, "a.com."), zone(2, "p.com.", True)],
        records={
            "Z1": [
                *apex("a.com."),
                rr("w.a.com.", "A", 300, "1.1.1.1"),
                rr("\\052.a.com.", "CNAME", 60, "w.a.com"),
                alias,
            ],
            "Z2": apex("p.com."),
        },
        vpcs={"Z2": [{"VPCRegion": "us-east-1", "VPCId": "vpc-9"}]},
    )
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    opts = export_opts()
    out = route53.export(9297, opts)
    assert out == [
        {
            "name": "a.com",
            "records": [
                {"name": "w.a.com", "type": "A", "values": ["1.1.1.1"]},
                {"name": "*.a.com", "type": "CNAME", "ttl": 60, "values": ["w.a.com"]},
            ],
        },
        {"name": "p.com", "private": True, "vpc": "vpc-9"},
    ]
    assert opts.notes == ["alias or special record al.a.com (A) of zone a.com left out"]
    seed.load_text(json.dumps({"version": 1, "hosted_zones": out}), "seed.json", tmp_path)
    assert (
        apply_seed(route53, monkeypatch, tmp_path, json.dumps({"version": 1, "hosted_zones": out}), f)
        and len(f.zones) == 2
    )


def test_route53_import_leaves_private_zones_out(monkeypatch):
    from awsemu import realaccount

    f = Route53(
        [zone(1, "a.com."), zone(2, "p.com.", True)],
        records={"Z1": [*apex("a.com."), rr("w.a.com.", "TXT", 300, '"v"')]},
    )
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f)
    opts = import_opts()
    assert route53.seed_import(object(), opts) == [
        {"name": "a.com", "records": [{"name": "w.a.com", "type": "TXT", "values": ['"v"']}]}
    ]
    assert opts.notes == ["private Route 53 zone p.com left out: it needs a VPC"]


# --------------------------------------------------------------------------- CloudWatch


TOPIC = f"{ACCOUNT.format('sns')}alerts"


def metric_alarm(name, threshold=500.0, actions=(), **more):
    return {
        "AlarmName": name,
        "AlarmArn": f"{ACCOUNT.format('cloudwatch')}alarm:{name}",
        "ActionsEnabled": True,
        "OKActions": [],
        "AlarmActions": list(actions),
        "InsufficientDataActions": [],
        "StateValue": "INSUFFICIENT_DATA",
        "MetricName": "Latency",
        "Namespace": "Shop",
        "Statistic": "Average",
        "Dimensions": [{"Name": "svc", "Value": "api"}],
        "Period": 60,
        "EvaluationPeriods": 1,
        "Threshold": threshold,
        "ComparisonOperator": "GreaterThanThreshold",
        **more,
    }


def composite(name):
    return {
        "AlarmName": name,
        "AlarmArn": f"{ACCOUNT.format('cloudwatch')}alarm:{name}",
        "AlarmRule": 'ALARM("a")',
        "StateValue": "OK",
    }


class CloudWatch(Checked):
    service = "cloudwatch"

    def __init__(self, metric=(), comps=(), **more):
        self.metric = {a["AlarmName"]: a for a in metric}
        self.comps = list(comps)

        def describe(AlarmNames=None, AlarmTypes=None, **kw):
            assert AlarmTypes, "DescribeAlarms gives metric alarms only unless asked for both"
            keep = lambda a: not AlarmNames or a["AlarmName"] in AlarmNames  # noqa: E731
            return {
                "MetricAlarms": [a for a in self.metric.values() if keep(a)] if "MetricAlarm" in AlarmTypes else [],
                "CompositeAlarms": [a for a in self.comps if keep(a)] if "CompositeAlarm" in AlarmTypes else [],
            }

        def put(AlarmName, **kw):
            self.metric[AlarmName] = metric_alarm(AlarmName, kw["Threshold"], kw["AlarmActions"])
            self.metric[AlarmName].update({k: v for k, v in kw.items() if k in self.metric[AlarmName]})
            if kw["AlarmDescription"]:
                self.metric[AlarmName]["AlarmDescription"] = kw["AlarmDescription"]
            return {}

        super().__init__(**{"describe_alarms": describe, "put_metric_alarm": put, **more})


def test_cloudwatch_names_include_composite_alarms_and_details_describe(monkeypatch):
    f = CloudWatch([metric_alarm("hot")], [composite("both")])
    assert cloudwatch.names(f) == ["hot", "both"]
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    arn = f"{ACCOUNT.format('cloudwatch')}alarm:both"
    assert cloudwatch.describe(parse_arn(arn), 9297, arn)["AlarmRule"] == 'ALARM("a")'
    assert cloudwatch.details(9297, "hot")["Threshold"] == 500.0
    with pytest.raises(RuntimeErrorWithHint, match="no alarm 'nope'"):
        cloudwatch.details(9297, "nope")
    with pytest.raises(UsageError):
        cloudwatch.describe(parse_arn(f"{ACCOUNT.format('cloudwatch')}dashboard/x"), 9297, "x")


FULL = (
    "alarms:\n  - {name: hot, namespace: Shop, metric: Latency, dimensions: {svc: api}, statistic: Average,"
    " period: 60, threshold: 500, comparison: GreaterThanThreshold, evaluation_periods: 1,"
    " actions: [{topic: alerts}], description: slow}\n"
)


def test_cloudwatch_apply_created_unchanged_updated(monkeypatch, tmp_path):
    f = CloudWatch([metric_alarm("old", 10.0)])
    text = (
        FULL
        + "  - {name: old, namespace: Shop, metric: Latency, dimensions: {svc: api}, threshold: 99, comparison: GreaterThanThreshold}\n"
    )
    rows = apply_seed(cloudwatch, monkeypatch, tmp_path, text, f)
    assert [r[:3] for r in rows] == [["alarm", "hot", "created"], ["alarm", "old", "updated"]]
    assert f.asked("put_metric_alarm")[0] == {
        "AlarmName": "hot",
        "AlarmDescription": "slow",
        "Namespace": "Shop",
        "MetricName": "Latency",
        "Dimensions": [{"Name": "svc", "Value": "api"}],
        "Statistic": "Average",
        "Period": 60,
        "Threshold": 500,
        "ComparisonOperator": "GreaterThanThreshold",
        "EvaluationPeriods": 1,
        "AlarmActions": [TOPIC],
    }
    assert f.metric["old"]["Threshold"] == 99
    # the second run: nothing differs, so nothing is put
    puts = len(f.asked("put_metric_alarm"))
    assert [r[2] for r in apply_seed(cloudwatch, monkeypatch, tmp_path, text, f)] == ["unchanged", "unchanged"]
    assert len(f.asked("put_metric_alarm")) == puts


@pytest.mark.parametrize(
    "change",
    [
        {"Namespace": "Other"},
        {"Dimensions": []},
        {"Period": 300},
        {"Statistic": "Sum"},
        {"AlarmActions": []},
        {"EvaluationPeriods": 3},
        {"ComparisonOperator": "LessThanThreshold"},
        {"AlarmDescription": "other"},
    ],
)
def test_cloudwatch_apply_updates_when_any_field_differs(monkeypatch, tmp_path, change):
    have = metric_alarm("hot", actions=[TOPIC], **{"AlarmDescription": "slow", **change})
    f = CloudWatch([have])
    assert apply_seed(cloudwatch, monkeypatch, tmp_path, FULL, f)[0][2] == "updated"


def test_cloudwatch_apply_reports_a_failure_and_goes_on(monkeypatch, tmp_path):
    f = CloudWatch(put_metric_alarm=boom("no such topic"))
    text = FULL + FULL.replace("hot", "hotter").replace("alarms:\n", "")
    rows = apply_seed(cloudwatch, monkeypatch, tmp_path, text, f)
    assert [r[2:] for r in rows] == [["failed", "no such topic"]] * 2


def test_cloudwatch_validation(tmp_path):
    text = (
        "alarms:\n  - {name: a, namespace: N, metric: M, threshold: high, comparison: Nope, period: 90, evaluation_periods: 0, statistic: p99, actions: [{topic: t}, {queue: q}]}\n"
        "  - {name: b}\n"
    )
    assert problems(text, tmp_path) == [
        "seed.yaml:2  alarms[0].statistic: must be one of Average, Sum, Minimum, Maximum, SampleCount",
        "seed.yaml:2  alarms[0].comparison: must be one of GreaterThanOrEqualToThreshold, GreaterThanThreshold, LessThanThreshold, LessThanOrEqualToThreshold",
        "seed.yaml:2  alarms[0].period: must be 1, 5, 10, 20 or 30, or a multiple of 60 (seconds)",
        "seed.yaml:2  alarms[0].evaluation_periods: must be at least 1",
        "seed.yaml:2  alarms[0].threshold: must be a number",
        "seed.yaml:2  alarms[0].actions[1]: give exactly one of topic, arn",
        "seed.yaml:3  alarms[1]: 'namespace' is required",
        "seed.yaml:3  alarms[1]: 'metric' is required",
        "seed.yaml:3  alarms[1]: 'comparison' is required: must be one of GreaterThanOrEqualToThreshold, GreaterThanThreshold, LessThanThreshold, LessThanOrEqualToThreshold",
        "seed.yaml:3  alarms[1]: 'threshold' is required (a number)",
    ]


def test_cloudwatch_warns_about_a_topic_the_seed_lacks(tmp_path):
    assert seed_of(FULL, tmp_path).warnings and not seed_of("topics:\n  - {name: alerts}\n" + FULL, tmp_path).warnings


def test_cloudwatch_export_keeps_metric_alarms_and_skips_the_rest(monkeypatch, tmp_path):
    f = CloudWatch(
        [
            metric_alarm("hot", actions=[TOPIC], AlarmDescription="slow"),
            metric_alarm("plain", Dimensions=[]),
            {k: v for k, v in metric_alarm("math").items() if k not in ("MetricName", "Statistic")},
        ],
        [composite("both")],
    )
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    opts = export_opts()
    out = cloudwatch.export(9297, opts)
    assert out[0] == {
        "name": "hot",
        "namespace": "Shop",
        "metric": "Latency",
        "dimensions": {"svc": "api"},
        "statistic": "Average",
        "period": 60,
        "threshold": 500.0,
        "comparison": "GreaterThanThreshold",
        "evaluation_periods": 1,
        "actions": [{"topic": "alerts"}],
        "description": "slow",
    }
    assert "dimensions" not in out[1] and [a["name"] for a in out] == ["hot", "plain"]
    assert opts.notes == ["2 CloudWatch alarms left out: composite, metric math or percentile alarms"]
    seed.load_text(json.dumps({"version": 1, "topics": [{"name": "alerts"}], "alarms": out}), "seed.json", tmp_path)


def test_cloudwatch_import_keeps_only_actions_to_imported_topics(monkeypatch):
    from awsemu import realaccount

    other = f"{ACCOUNT.format('sns')}elsewhere"
    lambda_arn = f"{ACCOUNT.format('lambda')}function:fn"
    f = CloudWatch([metric_alarm("hot", actions=[TOPIC, other, lambda_arn])])
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f)
    opts = import_opts(topics=[{"name": "alerts"}])
    (alarm,) = cloudwatch.seed_import(object(), opts)
    assert alarm["actions"] == [{"topic": "alerts"}]
    assert len(opts.notes) == 2 and all("left out action" in n for n in opts.notes)
    assert {op for op, _ in f.calls} == {"describe_alarms"}


# --------------------------------------------------------------------------- botocore


def test_every_operation_awsemu_calls_exists_in_botocore_with_those_arguments(monkeypatch, tmp_path):
    import botocore.session
    from botocore import xform_name

    fakes = {
        "acm": Acm([summary(1, "old.example.com")]),
        "route53": Route53([zone(1, "a.com.", True)], vpcs={"Z1": [{"VPCRegion": "us-east-1", "VPCId": "v"}]}),
        "cloudwatch": CloudWatch([metric_alarm("hot")], [composite("both")]),
    }
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: fakes[service])
    monkeypatch.setattr("awsemu.realaccount.client", lambda sess, service: fakes[service])
    text = (
        "certificates:\n  - {domain: new.com, alternative_names: [www.new.com]}\n"
        "hosted_zones:\n  - {name: a.com, private: true, vpc: v, records: [{name: w.a.com, type: A, values: [1.1.1.1]}]}\n"
        "  - {name: b.com}\n" + FULL
    )
    s = seed_of(text, tmp_path)
    for module in (acm, route53, cloudwatch):
        module.apply(s, 9297, Report())
        module.export(9297, export_opts())
        module.seed_import(object(), import_opts(topics=[{"name": "alerts"}]))
        module.names(fakes[module.SERVICE.name])
    acm.details(9297, "old.example.com")
    route53.details(9297, "a.com")
    cloudwatch.details(9297, "hot")
    sess = botocore.session.get_session()
    for service, f in fakes.items():
        model = sess.get_service_model(service)
        ops = {xform_name(n): n for n in model.operation_names}
        client = sess.create_client(service, region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b")
        for name, kwargs in f.calls:
            assert name in ops, f"{service} has no operation {name}"
            assert set(kwargs) <= set(model.operation_model(ops[name]).input_shape.members)
        assert all(client.can_paginate(op) for op in f.paged)
    assert "request_certificate" in {n for n, _ in fakes["acm"].calls}
    assert {"get_hosted_zone", "change_resource_record_sets", "create_hosted_zone"} <= {
        n for n, _ in fakes["route53"].calls
    }
    assert "put_metric_alarm" in {n for n, _ in fakes["cloudwatch"].calls}
