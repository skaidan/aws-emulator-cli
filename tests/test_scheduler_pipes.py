"""``awsemu events schedules|pipes`` and the ``schedules`` and ``pipes`` seed sections, with fake clients."""

import json

import pytest

from awsemu import seed
from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.commands import events as cmd
from awsemu.errors import UsageError
from awsemu.seeding import Report
from awsemu.services import events as ev
from awsemu.services import pipes as pipes_svc
from awsemu.services import scheduler as sched
from tests.test_services import FakeClient, patch_client

ACC = "arn:aws:{}:us-east-1:000000000000:{}"
ROLE = "arn:aws:iam::000000000000:role/awsemu-scheduler-role"
PIPE_ROLE = "arn:aws:iam::000000000000:role/awsemu-pipes-role"
QUEUE = ACC.format("sqs", "jobs")
NOT_FOUND = type("ResourceNotFoundException", (Exception,), {})


def schedule(name="nightly", group="default", expr="rate(5 minutes)", **more):
    return {
        "Name": name,
        "GroupName": group,
        "ScheduleExpression": expr,
        "ScheduleExpressionTimezone": "UTC",
        "State": "ENABLED",
        "Target": {"Arn": QUEUE, "RoleArn": ROLE},
        **more,
    }


def sched_client(found=(), **more):
    """A scheduler: the schedules it has, keyed by (group, name); anything else is not found."""
    by_key = {(s["GroupName"], s["Name"]): s for s in found}

    def get(**kw):
        try:
            return by_key[(kw["GroupName"], kw["Name"])]
        except KeyError:
            raise NOT_FOUND("not found") from None

    return FakeClient(
        list_schedules=lambda **kw: {
            "Schedules": [
                {"Name": s["Name"], "GroupName": s["GroupName"]}
                for s in found
                if kw.get("GroupName") in (None, s["GroupName"])
            ]
        },
        **{"get_schedule": get, "get_schedule_group": lambda **kw: {}, **more},
    )


def pipe(name="orders", state="RUNNING", **more):
    return {
        "Name": name,
        "CurrentState": state,
        "DesiredState": "RUNNING",
        "Source": ACC.format("sqs", "orders"),
        "Target": ACC.format("lambda", "function:handle"),
        "RoleArn": PIPE_ROLE,
        **more,
    }


def pipes_client(found=(), **more):
    by_name = {p["Name"]: p for p in found}

    def describe(**kw):
        try:
            return by_name[kw["Name"]]
        except KeyError:
            raise NOT_FOUND("not found") from None

    return FakeClient(list_pipes={"Pipes": list(found)}, describe_pipe=describe, **more)


def call(f, op):
    return [kw for name, kw in f.calls if name == op]


def wire(monkeypatch, **by_service):
    """Fake the clients the seed hooks make (and the role the emulator would create)."""
    iam = FakeClient(get_role={"Role": {"Arn": ROLE}})
    clients = {"iam": iam, "sqs": FakeClient(), **by_service}
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: clients[service])
    monkeypatch.setattr(sched, "ensure_service_role", lambda *a: ROLE)
    monkeypatch.setattr(pipes_svc, "ensure_service_role", lambda *a: PIPE_ROLE)
    monkeypatch.setattr(sched, "client_error", lambda: NOT_FOUND)
    monkeypatch.setattr(pipes_svc, "client_error", lambda: NOT_FOUND)


def apply_with(module, text, tmp_path):
    report = Report()
    module.apply(seed.load_text(text, "seed.yaml", tmp_path), 9297, report)
    return report.rows


# --------------------------------------------------------------------------- the commands


@pytest.fixture
def emulator(monkeypatch, running):
    patch_client(monkeypatch, cmd, FakeClient())


def test_schedules_table_and_group_filter(runner, monkeypatch, running):
    f = sched_client([schedule(), schedule("weekly", "ops", "cron(0 2 ? * MON *)", State="DISABLED")])
    patch_client(monkeypatch, cmd, f)
    out = runner.invoke(cli, ["events", "schedules"]).output
    assert "nightly" in out and "ops" in out and "cron(0 2 ? * MON *)" in out and "DISABLED" in out
    assert "jobs" in out and "arn:aws:sqs" not in out  # the target by its short name
    only = runner.invoke(cli, ["events", "schedules", "--group", "ops"]).output
    assert "weekly" in only and "nightly" not in only


def test_schedules_json_and_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, sched_client([schedule(ScheduleExpressionTimezone="Europe/Madrid")]))
    assert json.loads(runner.invoke(cli, ["events", "schedules", "--json"]).output) == [
        {
            "name": "nightly",
            "group": "default",
            "expression": "rate(5 minutes)",
            "timezone": "Europe/Madrid",
            "state": "ENABLED",
            "target": QUEUE,
        }
    ]
    patch_client(monkeypatch, cmd, sched_client())
    assert "No schedules" in runner.invoke(cli, ["events", "schedules"]).output


def test_pipes_table_json_and_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, pipes_client([pipe()]))
    out = runner.invoke(cli, ["events", "pipes"]).output
    assert "orders" in out and "RUNNING" in out and "function:handle" in out
    assert json.loads(runner.invoke(cli, ["events", "pipes", "--json"]).output) == [
        {"name": "orders", "state": "RUNNING", "source": ACC.format("sqs", "orders"), "target": pipe()["Target"]}
    ]
    patch_client(monkeypatch, cmd, pipes_client())
    assert "No pipes" in runner.invoke(cli, ["events", "pipes"]).output


def test_registry_hooks(monkeypatch):
    f = sched_client([schedule(), schedule("weekly", "ops")])
    assert sched.names(f) == ["nightly", "ops/weekly"]
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    assert sched.details(9297, "ops/weekly")["GroupName"] == "ops"
    assert sched.details(9297, "nightly")["Name"] == "nightly"
    full = ACC.format("scheduler", "schedule/ops/weekly")
    assert sched.describe(parse_arn(full), 9297, full)["Name"] == "weekly"
    with pytest.raises(UsageError):
        bad = ACC.format("scheduler", "schedule-group/ops")
        sched.describe(parse_arn(bad), 9297, bad)

    p = pipes_client([pipe()])
    assert pipes_svc.names(p) == ["orders"]
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: p)
    assert pipes_svc.details(9297, "orders")["Name"] == "orders"
    full = ACC.format("pipes", "pipe/orders")
    assert pipes_svc.describe(parse_arn(full), 9297, full)["Name"] == "orders"
    with pytest.raises(UsageError):
        bad = ACC.format("pipes", "nope")
        pipes_svc.describe(parse_arn(bad), 9297, bad)


# --------------------------------------------------------------------------- shortcuts


def test_shortcuts_to_arns_and_back(monkeypatch):
    stream = ACC.format("dynamodb", "table/t/stream/2026")
    monkeypatch.setattr(
        "awsemu.clients.client",
        lambda service, port: FakeClient(describe_table={"Table": {"LatestStreamArn": stream}}),
    )
    cases = {
        "queue": ("jobs", QUEUE),
        "function": ("fn", ACC.format("lambda", "function:fn")),
        "topic": ("t", ACC.format("sns", "t")),
        "stream": ("s", ACC.format("kinesis", "stream/s")),
        "bus": ("b", ACC.format("events", "event-bus/b")),
        "table": ("t", stream),
        "arn": (ACC.format("sqs", "x"), ACC.format("sqs", "x")),
    }
    for kind, (name, arn) in cases.items():
        assert ev.shortcut_arn({kind: name}, 9297) == arn
        assert ev.shortcut_from_arn(arn) == ({kind: name} if kind != "arn" else {"queue": "x"})
    assert ev.shortcut_from_arn(ACC.format("states", "stateMachine:m")) == {
        "arn": ACC.format("states", "stateMachine:m")
    }
    assert ev.shortcut_from_arn("not an arn") == {"arn": "not an arn"}
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: FakeClient(describe_table={"Table": {}}))
    with pytest.raises(RuntimeError, match="has no stream"):
        ev.shortcut_arn({"table": "t"}, 9297)


# --------------------------------------------------------------------------- apply: schedules

TEXT = (
    "schedules:\n  - name: nightly\n    expression: rate(5 minutes)\n    target: {queue: jobs}\n"
    "    input: {a: 1}\n    description: Hi\n"
)


def test_apply_schedule_created_in_a_new_group(monkeypatch, tmp_path):
    f = sched_client(get_schedule_group=lambda **kw: (_ for _ in ()).throw(NOT_FOUND("no group")))
    wire(monkeypatch, scheduler=f)
    text = TEXT.replace(
        "name: nightly", "name: nightly\n    group: ops\n    timezone: Europe/Madrid\n    enabled: false"
    )
    assert apply_with(sched, text, tmp_path) == [["schedule", "ops/nightly", "created", "rate(5 minutes)"]]
    assert call(f, "create_schedule_group") == [{"Name": "ops"}]
    made = call(f, "create_schedule")[0]
    assert made["GroupName"] == "ops" and made["State"] == "DISABLED" and made["Description"] == "Hi"
    assert made["ScheduleExpressionTimezone"] == "Europe/Madrid" and made["FlexibleTimeWindow"] == {"Mode": "OFF"}
    assert made["Target"] == {"Arn": QUEUE, "RoleArn": ROLE, "Input": '{"a": 1}'}


def test_apply_schedule_unchanged_and_updated(monkeypatch, tmp_path):
    have = schedule(Description="Hi", Target={"Arn": QUEUE, "RoleArn": ROLE, "Input": '{"a": 1}'})
    f = sched_client([have])
    wire(monkeypatch, scheduler=f)
    assert apply_with(sched, TEXT, tmp_path)[0][2] == "unchanged"
    assert call(f, "create_schedule") == call(f, "update_schedule") == call(f, "create_schedule_group") == []
    for change in (
        ("rate(5 minutes)", "rate(1 minute)"),
        ("Hi", "Bye"),
        ("queue: jobs", "queue: other"),
        ("{a: 1}", "x"),
    ):
        f = sched_client([have])
        wire(monkeypatch, scheduler=f)
        assert apply_with(sched, TEXT.replace(*change), tmp_path)[0][2] == (
            "unchanged" if change[0] == change[1] else "updated"
        )
        assert len(call(f, "update_schedule")) == (change[0] != change[1])


def test_apply_schedule_keeps_a_string_input_and_the_given_role(monkeypatch, tmp_path):
    f = sched_client()
    wire(monkeypatch, scheduler=f)
    text = (
        "schedules:\n  - {name: s, expression: 'at(2030-01-01T09:00:00)', target: {arn: 'arn:aws:sqs:x:y:z'},"
        " input: hi, role: my-role}\n"
    )
    apply_with(sched, text, tmp_path)
    assert call(f, "create_schedule")[0]["Target"] == {"Arn": "arn:aws:sqs:x:y:z", "RoleArn": "my-role", "Input": "hi"}


def test_apply_schedule_failure_goes_on(monkeypatch, tmp_path):
    def refuse(**kw):
        raise RuntimeError("boom")

    f = sched_client(create_schedule=refuse)
    wire(monkeypatch, scheduler=f)
    text = TEXT + "  - {name: other, expression: 'rate(1 minute)', target: {queue: jobs}}\n"
    rows = apply_with(sched, text, tmp_path)
    assert rows[0] == ["schedule", "nightly", "failed", "boom"] and rows[1][2] == "failed"


# --------------------------------------------------------------------------- apply: pipes

PIPE_TEXT = (
    "pipes:\n  - name: orders\n    source: {queue: orders}\n    target: {function: handle}\n"
    "    filter: {body: {type: [order]}}\n    description: Hi\n"
)
FILTERED = {"SourceParameters": {"FilterCriteria": {"Filters": [{"Pattern": '{"body": {"type": ["order"]}}'}]}}}


def test_apply_pipe_created(monkeypatch, tmp_path):
    f = pipes_client()
    wire(monkeypatch, pipes=f)
    assert apply_with(pipes_svc, PIPE_TEXT + "    enabled: false\n", tmp_path) == [
        ["pipe", "orders", "created", "stopped"]
    ]
    made = call(f, "create_pipe")[0]
    assert made["Source"] == ACC.format("sqs", "orders") and made["Target"] == ACC.format("lambda", "function:handle")
    assert made["RoleArn"] == PIPE_ROLE and made["DesiredState"] == "STOPPED" and made["Description"] == "Hi"
    assert made["SourceParameters"] == FILTERED["SourceParameters"]


def test_apply_pipe_unchanged_and_updated(monkeypatch, tmp_path):
    have = pipe(Description="Hi", **FILTERED)
    f = pipes_client([have])
    wire(monkeypatch, pipes=f)
    assert apply_with(pipes_svc, PIPE_TEXT, tmp_path) == [["pipe", "orders", "unchanged", ""]]
    for change in (
        ("handle", "other"),
        ("Hi", "Bye"),
        ("    filter: {body: {type: [order]}}\n", ""),
        ("orders\n", "orders\n    enabled: false\n"),
    ):
        f = pipes_client([have])
        wire(monkeypatch, pipes=f)
        assert apply_with(pipes_svc, PIPE_TEXT.replace(*change), tmp_path)[0][2] == "updated"
        assert len(call(f, "update_pipe")) == 1 and call(f, "create_pipe") == []
    sent = call(f, "update_pipe")[0]
    assert sent["DesiredState"] == "STOPPED" and sent["SourceParameters"] == FILTERED["SourceParameters"]


def test_apply_pipe_waits_for_a_busy_pipe_and_refuses_a_new_source(monkeypatch, tmp_path):
    states = iter(["CREATING", "UPDATING", "RUNNING"])
    busy = pipe(Description="old", **FILTERED)
    f = pipes_client([busy])
    f.responses["describe_pipe"] = lambda **kw: (
        {**busy, "CurrentState": next(states, "RUNNING")} if f.calls and len(call(f, "describe_pipe")) > 1 else busy
    )
    wire(monkeypatch, pipes=f)
    monkeypatch.setattr("time.sleep", lambda s: None)
    assert apply_with(pipes_svc, PIPE_TEXT, tmp_path)[0][2] == "updated"
    f = pipes_client([pipe(**FILTERED)])
    wire(monkeypatch, pipes=f)
    rows = apply_with(pipes_svc, PIPE_TEXT.replace("orders}", "other}"), tmp_path)
    assert rows[0][2] == "failed" and "source can't change" in rows[0][3] and call(f, "update_pipe") == []


def test_apply_pipe_table_without_a_stream_fails(monkeypatch, tmp_path):
    wire(monkeypatch, pipes=pipes_client(), dynamodb=FakeClient(describe_table={"Table": {}}))
    text = "pipes:\n  - {name: p, source: {table: t}, target: {queue: q}}\n"
    rows = apply_with(pipes_svc, text, tmp_path)
    assert rows[0][2] == "failed" and "has no stream" in rows[0][3]


# --------------------------------------------------------------------------- validation


def problems(text, tmp_path):
    with pytest.raises(seed.SeedError) as info:
        seed.load_text(text, "seed.yaml", tmp_path)
    return [p.format("seed.yaml") for p in info.value.problems]


def test_validation(tmp_path):
    text = (
        "schedules:\n"
        "  - {name: a}\n"
        "  - {name: b, expression: later, target: {queue: q, arn: x}}\n"
        "  - {name: c, expression: 'rate(1 minute)', target: {sqs: q}, input: 3, group: 1, enabled: x}\n"
        "  - {name: d, expression: 'at(2030-01-01T09:00:00)', target: {queue: ''}}\n"
        "  - {name: d, expression: 'rate(1 minute)', target: {function: f}}\n"
        "  - {name: d, group: g, expression: 'cron(0 1 * * ? *)', target: {topic: t}}\n"
        "pipes:\n"
        "  - {name: a}\n"
        "  - {name: b, source: {queue: q, stream: s}, target: {bus: b}, filter: x}\n"
        "  - {name: c, source: {topic: t}, target: {table: t}}\n"
    )
    expr = "like 'rate(5 minutes)', 'cron(0 12 * * ? *)' or 'at(2030-01-01T09:00:00)'"
    assert problems(text, tmp_path) == [
        f"seed.yaml:2  schedules[0]: 'expression' is required: {expr}",
        "seed.yaml:2  schedules[0]: 'target' is required: a mapping with one of queue, function, topic, arn",
        f"seed.yaml:3  schedules[1].expression: must look {expr}",
        "seed.yaml:3  schedules[1].target: give exactly one of queue, function, topic, arn",
        "seed.yaml:4  schedules[2].group: must be text",
        "seed.yaml:4  schedules[2].enabled: must be true or false",
        "seed.yaml:4  schedules[2].input: must be text or a mapping (it is sent as JSON)",
        "seed.yaml:4  schedules[2].target.sqs: unknown field (allowed: arn, function, queue, topic)",
        "seed.yaml:4  schedules[2].target: give exactly one of queue, function, topic, arn",
        "seed.yaml:5  schedules[3].target.queue: must be a name (or an ARN, for 'arn')",
        "seed.yaml:6  schedules[4].name: duplicate schedule 'd' (also at schedules[3])",
        "seed.yaml:9  pipes[0]: 'source' is required: a mapping with one of queue, stream, table, arn",
        "seed.yaml:9  pipes[0]: 'target' is required: a mapping with one of queue, function, topic, bus, arn",
        "seed.yaml:10  pipes[1].filter: must be a mapping (an EventBridge event pattern)",
        "seed.yaml:10  pipes[1].source: give exactly one of queue, stream, table, arn",
        "seed.yaml:11  pipes[2].source.topic: unknown field (allowed: arn, queue, stream, table)",
        "seed.yaml:11  pipes[2].source: give exactly one of queue, stream, table, arn",
        "seed.yaml:11  pipes[2].target.table: unknown field (allowed: arn, bus, function, queue, topic)",
        "seed.yaml:11  pipes[2].target: give exactly one of queue, function, topic, bus, arn",
    ]


def test_unknown_names_only_warn(tmp_path):
    s = seed.load_text(
        "queues: [{name: jobs}]\nschedules:\n  - {name: a, expression: 'rate(1 minute)', target: {queue: jobs}}\n"
        "  - {name: b, expression: 'rate(1 minute)', target: {function: nope}}\n"
        "pipes:\n  - {name: p, source: {queue: jobs}, target: {topic: nope}}\n",
        "seed.yaml",
        tmp_path,
    )
    assert [w.split(":")[0] for w in s.warnings] == ["schedules[1].target.function", "pipes[0].target.topic"]


# --------------------------------------------------------------------------- export and import

SCHEDULES = [
    schedule(Description="Hi", Target={"Arn": QUEUE, "RoleArn": ROLE, "Input": "{}"}),
    schedule(
        "weekly",
        "ops",
        "cron(0 2 ? * MON *)",
        State="DISABLED",
        ScheduleExpressionTimezone="Europe/Madrid",
        Target={"Arn": ACC.format("states", "stateMachine:m"), "RoleArn": "arn:aws:iam::000000000000:role/mine"},
    ),
]
PIPES = [
    pipe(Description="Hi", **FILTERED),
    pipe(
        "moved",
        DesiredState="STOPPED",
        Source=ACC.format("kinesis", "stream/s"),
        Target=ACC.format("events", "event-bus/b"),
        RoleArn="r",
    ),
]
EXPORTED_SCHEDULES = [
    {
        "name": "nightly",
        "expression": "rate(5 minutes)",
        "description": "Hi",
        "target": {"queue": "jobs"},
        "input": "{}",
    },
    {
        "name": "weekly",
        "group": "ops",
        "expression": "cron(0 2 ? * MON *)",
        "timezone": "Europe/Madrid",
        "enabled": False,
        "target": {"arn": ACC.format("states", "stateMachine:m")},
        "role": "arn:aws:iam::000000000000:role/mine",
    },
]
EXPORTED_PIPES = [
    {
        "name": "orders",
        "source": {"queue": "orders"},
        "target": {"function": "handle"},
        "filter": {"body": {"type": ["order"]}},
        "description": "Hi",
    },
    {"name": "moved", "source": {"stream": "s"}, "target": {"bus": "b"}, "enabled": False, "role": "r"},
]


def opts(data=None):
    return seed.ImportOptions(region="eu-west-1", account="123456789012", data=data or {})


def test_export_gives_shortcuts_and_drops_the_default_role(monkeypatch, tmp_path):
    wire(monkeypatch, scheduler=sched_client(SCHEDULES), pipes=pipes_client(PIPES))
    out = {"version": 1, "schedules": sched.export(9297, None), "pipes": pipes_svc.export(9297, None)}
    assert out["schedules"] == EXPORTED_SCHEDULES and out["pipes"] == EXPORTED_PIPES
    seed.load_text(json.dumps(out), "seed.json", tmp_path)  # a valid seed


def test_export_applies_to_the_same_thing(monkeypatch, tmp_path):
    wire(monkeypatch, scheduler=sched_client(SCHEDULES[:1]), pipes=pipes_client(PIPES[:1]))
    text = json.dumps({"schedules": sched.export(9297, None), "pipes": pipes_svc.export(9297, None)})
    assert apply_with(sched, text, tmp_path)[0][2] == "unchanged"
    assert apply_with(pipes_svc, text, tmp_path)[0][2] == "unchanged"


def test_export_skips_pipes_the_emulator_cant_route(monkeypatch):
    ambiguous = type("AmbiguousService", (Exception,), {})

    def clash(**kw):
        raise ambiguous("2 emulated services all claim requests for 'pipes'")

    wire(monkeypatch, pipes=FakeClient(list_pipes=clash))
    monkeypatch.setattr(pipes_svc, "client_error", lambda: ambiguous)
    o = seed.ExportOptions(None, None, True)  # type: ignore[arg-type]
    assert pipes_svc.export(9297, o) == [] and "API Gateway stage named v1" in o.notes[0]


def test_import_keeps_what_points_at_imported_resources(monkeypatch):
    from awsemu import realaccount

    f = sched_client(SCHEDULES)
    p = pipes_client(PIPES)
    monkeypatch.setattr(realaccount, "client", lambda sess, service: f if service == "scheduler" else p)
    o = opts({"queues": [{"name": "jobs"}, {"name": "orders"}], "functions": [{"name": "handle"}]})
    assert sched.seed_import(object(), o) == [EXPORTED_SCHEDULES[0]]
    assert pipes_svc.seed_import(object(), o) == [EXPORTED_PIPES[0]]
    assert o.notes == [
        "schedule ops/weekly: left out (its target isn't imported)",
        "pipe moved: left out (its source or target isn't imported)",
    ]
    o = opts({"queues": [{"name": "jobs"}]})
    assert [e["name"] for e in sched.seed_import(object(), o)] == ["nightly"]
    assert pipes_svc.seed_import(object(), o) == []
