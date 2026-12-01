"""``awsemu cwlogs`` and the tail code it shares with ``lambda logs``, with a fake CloudWatch Logs client."""

import json

import pytest
from botocore.exceptions import ClientError

from awsemu.cli import cli
from awsemu.commands import cwlogs as cwlogs_mod
from awsemu.commands import lambda_ as lambda_mod
from awsemu.services import logs as logs_service
from tests.test_services import FakeClient, patch_client


def ev(ts, msg, id_, stream="s1"):
    return {"timestamp": ts, "message": msg, "eventId": id_, "logStreamName": stream}


class NotFound(ClientError):
    def __init__(self):
        super().__init__({"Error": {"Code": "ResourceNotFoundException", "Message": "nope"}}, "FilterLogEvents")


class Scripted:
    """filter_log_events returns one scripted page list per poll (an Exception is raised); records the calls."""

    def __init__(self, *polls):
        self.polls = list(polls)
        self.calls = []

    def get_paginator(self, op):
        assert op == "filter_log_events"
        outer = self

        class P:
            def paginate(self, **kwargs):
                outer.calls.append(kwargs)
                poll = outer.polls.pop(0)
                if isinstance(poll, BaseException):
                    raise poll
                return iter([{"events": poll}])

        return P()


def test_ls_table(runner, monkeypatch, running):
    fake = FakeClient(
        describe_log_groups=[
            {"logGroups": [{"logGroupName": "/a", "storedBytes": 2048, "retentionInDays": 14, "creationTime": 0}]},
            {"logGroups": [{"logGroupName": "/b"}]},
        ]
    )
    patch_client(monkeypatch, cwlogs_mod, fake)
    out = runner.invoke(cli, ["cwlogs", "ls", "--prefix", "/"]).output
    assert "/a" in out and "2.0 KiB" in out and "14 days" in out and "/b" in out and "never expires" in out


def test_ls_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cwlogs_mod, FakeClient(describe_log_groups=[{"logGroups": []}]))
    assert "No log groups" in runner.invoke(cli, ["cwlogs", "ls"]).output


def test_tail_prints_and_passes_the_filter(runner, monkeypatch, running):
    fake = Scripted([ev(1_700_000_000_000, "boom\n", "e1", "web")])
    patch_client(monkeypatch, cwlogs_mod, fake)
    result = runner.invoke(cli, ["cwlogs", "tail", "/app", "--filter", "boom", "--since", "5"])
    assert result.exit_code == 0, result.output
    assert "web  boom" in result.output
    assert fake.calls[0]["logGroupName"] == "/app" and fake.calls[0]["filterPattern"] == "boom"
    fake = Scripted([])
    patch_client(monkeypatch, cwlogs_mod, fake)
    runner.invoke(cli, ["cwlogs", "tail", "/app"])
    assert "filterPattern" not in fake.calls[0]


def test_tail_json_lines(runner, monkeypatch, running):
    patch_client(monkeypatch, cwlogs_mod, Scripted([ev(1, "a", "e1"), ev(2, "b", "e2")]))
    lines = [json.loads(x) for x in runner.invoke(cli, ["cwlogs", "tail", "/app", "--json"]).output.splitlines()]
    assert [x["message"] for x in lines] == ["a", "b"] and lines[0]["eventId"] == "e1"


def test_tail_missing_group_fails(runner, monkeypatch, running):
    patch_client(monkeypatch, cwlogs_mod, Scripted(NotFound()))
    result = runner.invoke(cli, ["cwlogs", "tail", "/nope"])
    assert result.exit_code == 1
    assert "no log group /nope" in result.output


def test_tail_follow_waits_for_the_group_then_prints_new_events(runner, monkeypatch, running):
    fake = Scripted(NotFound(), [ev(5, "late", "e1")], [ev(5, "late", "e1")])
    patch_client(monkeypatch, cwlogs_mod, fake)
    sleeps = []

    def fake_sleep(s):
        sleeps.append(s)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr("time.sleep", fake_sleep)
    result = runner.invoke(cli, ["cwlogs", "tail", "/later", "-f"])
    assert result.exit_code == 0, result.output
    assert "waiting for it" in result.output
    assert result.output.count("late") == 1


def test_follow_yields_only_new_events_and_bounds_its_ids():
    fake = Scripted(
        [ev(10, "a", "a"), ev(10, "b", "b")],
        [ev(10, "a", "a"), ev(10, "b", "b"), ev(10, "c", "c")],  # c arrived late, same timestamp
        [ev(10, "c", "c"), ev(11, "d", "d")],
        [ev(11, "d", "d")],
        [],
    )
    sleeps = []
    gen = logs_service.follow(fake, "/g", 0, "x", sleep=sleeps.append, interval=0.5)
    got = []
    for e in gen:
        got.append(e["eventId"])
        if len(got) == 4:
            break
    assert got == ["a", "b", "c", "d"]
    assert [c["startTime"] for c in fake.calls] == [0, 10, 10]
    assert all(c["filterPattern"] == "x" for c in fake.calls)
    assert sleeps == []  # every poll so far found something new


def test_follow_sleeps_only_when_idle_and_keeps_one_timestamp_of_ids():
    fake = Scripted([ev(1, "a", "a")], [ev(1, "a", "a")], [ev(1, "a", "a"), ev(2, "b", "b")], [ev(2, "b", "b")])
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    got = []
    with pytest.raises(KeyboardInterrupt):
        for e in logs_service.follow(fake, "/g", 0, sleep=sleep, interval=0.25):
            got.append(e["eventId"])
    assert got == ["a", "b"] and sleeps == [0.25, 0.25]


def test_follow_lets_not_found_propagate():
    with pytest.raises(NotFound):
        next(logs_service.follow(Scripted(NotFound()), "/g", 0))


def test_events_pass_the_filter_only_when_given():
    fake = Scripted([ev(1, "a", "a")], [])
    assert logs_service.events(fake, "/g", 7) == [ev(1, "a", "a")]
    logs_service.events(fake, "/g", 7, "ERR")
    assert fake.calls == [
        {"logGroupName": "/g", "startTime": 7},
        {"logGroupName": "/g", "startTime": 7, "filterPattern": "ERR"},
    ]


def test_log_group_completion(monkeypatch):
    fake = FakeClient(describe_log_groups=[{"logGroups": [{"logGroupName": "/a"}, {"logGroupName": "/b"}]}])
    assert logs_service.SERVICE.completions["log-group"](fake, "") == ["/a", "/b"]


def test_lambda_logs_missing_group_explains(runner, monkeypatch, running):
    patch_client(monkeypatch, lambda_mod, Scripted(NotFound()))
    result = runner.invoke(cli, ["lambda", "logs", "fn"])
    assert result.exit_code == 0
    assert "No log group /aws/lambda/fn" in result.output
    assert "doesn't send Lambda output to CloudWatch Logs" in result.output


def test_lambda_logs_prints_events(runner, monkeypatch, running):
    patch_client(monkeypatch, lambda_mod, Scripted([ev(1_700_000_000_000, "hello\n", "e1")]))
    result = runner.invoke(cli, ["lambda", "logs", "fn"])
    assert result.exit_code == 0 and "  hello" in result.output
