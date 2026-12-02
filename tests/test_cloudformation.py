"""``awsemu stack`` and the CloudFormation service, with a fake CloudFormation shaped like the emulator's."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from botocore.exceptions import ClientError

from awsemu import clients
from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.errors import UsageError
from awsemu.services import cloudformation as svc
from tests.test_services import FakeClient

META = {"ResponseMetadata": {"HTTPStatusCode": 200}}  # botocore adds it to every answer
T0 = datetime(2026, 12, 2, 9, 0, 0, tzinfo=UTC)
STACK_ID = "arn:aws:cloudformation:us-east-1:000000000000:stack/app/6c3a1d1e-1111-2222-3333-444455556666"
QUEUE_URL = "https://127.0.0.1:9297/000000000000/jobs"


def err(code, op, message="x"):
    return ClientError({"Error": {"Code": code, "Message": message}}, op)


def resource(logical, rtype, physical, status="CREATE_COMPLETE"):
    return {
        "StackName": "app",
        "StackId": STACK_ID,
        "LogicalResourceId": logical,
        "PhysicalResourceId": physical,
        "ResourceType": rtype,
        "Timestamp": T0,
        "ResourceStatus": status,
    }


RESOURCES = [
    resource("Jobs", "AWS::SQS::Queue", QUEUE_URL),
    resource("Files", "AWS::S3::Bucket", "files"),
    resource("Url", "AWS::Lambda::Url", "app-Url-ABC123"),
    resource("Handle", "AWS::CloudFormation::WaitConditionHandle", "https://127.0.0.1:9297/handle"),
]


class Cfn(FakeClient):
    """One stack: its status, events and resources. ``execute_change_set`` starts an operation that ends
    after one more look at the stack, with ``final`` as its status."""

    def __init__(self, status=None, final="CREATE_COMPLETE", changes=True, resources=RESOURCES, outputs=None):
        self.status, self.final, self.changes, self.resources, self.outputs = status, final, changes, resources, outputs
        self.kind = None
        self.pending = False
        self.looks = 0
        self.events = []  # oldest first
        self.deleted = []
        if status:
            self.add("app", "AWS::CloudFormation::Stack", status)
        super().__init__(
            describe_stacks=self.stacks_page,
            describe_stack_events=lambda **kw: {"StackEvents": list(reversed(self.events))},
            describe_stack_resources=lambda **kw: {"StackResources": self.resources},
            create_change_set=self.create,
            describe_change_set=self.change_set,
            execute_change_set=self.execute,
            delete_stack=self.delete,
        )

    def add(self, logical, rtype, status, reason=None):
        event = {
            "StackId": STACK_ID,
            "EventId": f"e{len(self.events)}",
            "StackName": "app",
            "LogicalResourceId": logical,
            "PhysicalResourceId": "",
            "ResourceType": rtype,
            "Timestamp": T0 + timedelta(seconds=len(self.events)),
            "ResourceStatus": status,
        }
        if reason:
            event["ResourceStatusReason"] = reason
        self.events.append(event)

    def stacks_page(self, StackName=None, **kw):
        if self.pending:
            self.looks += 1
        if self.looks > 2:  # the operation ends at the third look at the stack
            self.pending, self.looks, self.status = False, 0, self.final
            self.add("Jobs", "AWS::SQS::Queue", "CREATE_COMPLETE")
            self.add("app", "AWS::CloudFormation::Stack", self.final)
        if not self.status or (StackName and StackName not in ("app", STACK_ID)):
            if StackName:
                raise err("ValidationError", "DescribeStacks", f"Stack with id {StackName} does not exist")
            return {"Stacks": []}
        stack = {
            "StackId": STACK_ID,
            "StackName": "app",
            "CreationTime": T0,
            "StackStatus": self.status,
        }
        if self.status.endswith("ROLLBACK_COMPLETE"):
            stack["StackStatusReason"] = "The following resource(s) failed to create: [Files]. "
        if self.outputs:
            stack["Outputs"] = self.outputs
        return {"Stacks": [stack]}

    def create(self, **kw):
        self.kind = kw["ChangeSetType"]
        if self.kind == "CREATE":
            self.status = "REVIEW_IN_PROGRESS"
        return {"Id": "arn:aws:cloudformation:us-east-1:000000000000:changeSet/cs/1", "StackId": STACK_ID}

    def change_set(self, **kw):
        base = {"ChangeSetName": kw["ChangeSetName"], "StackName": "app", "CreationTime": T0, "Changes": []}
        if self.changes:
            return {**base, "Status": "CREATE_COMPLETE", "ExecutionStatus": "AVAILABLE"}
        reason = (
            "The submitted information didn't contain changes. Submit different information to create a change set."
        )
        return {**base, "Status": "FAILED", "ExecutionStatus": "UNAVAILABLE", "StatusReason": reason}

    def execute(self, **kw):
        self.pending, self.looks = True, 0
        self.status = f"{self.kind}_IN_PROGRESS"
        self.add("app", "AWS::CloudFormation::Stack", self.status, "User Initiated")
        return dict(META)

    def delete(self, StackName):
        self.deleted.append(StackName)
        self.status = None
        return {}

    def ops(self):
        return [op for op, _ in self.calls]


def services(monkeypatch, cfn, **others):
    """``clients.client`` answers the fake CloudFormation and, for the other services, ``others`` (or nothing there)."""

    def client(service, port):
        if service == "cloudformation":
            return cfn
        return others.get(service, FakeClient())

    monkeypatch.setattr(clients, "client", client)


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)


def there(**by_service):
    """Fakes of the services a stack's resources live in: the queue is there, the bucket isn't."""
    return {
        "sqs": FakeClient(get_queue_attributes={"Attributes": {"QueueArn": "arn:aws:sqs:us-east-1:0:jobs"}, **META}),
        "s3": FakeClient(head_bucket=lambda **kw: (_ for _ in ()).throw(err("404", "HeadBucket"))),
        **by_service,
    }


# --------------------------------------------------------------------------- deploy


def test_create_a_stack_and_say_which_resources_are_not_there(monkeypatch):
    cfn = Cfn()
    services(monkeypatch, cfn, **there())
    seen = []
    notes = []
    out = svc.deploy(9297, "app", "{}", {"Env": "dev"}, on_event=seen.append, on_note=notes.append)

    assert cfn.ops()[:3] == ["describe_stacks", "create_change_set", "describe_change_set"]
    create = next(kw for op, kw in cfn.calls if op == "create_change_set")
    assert create["ChangeSetType"] == "CREATE" and create["StackName"] == "app" and create["TemplateBody"] == "{}"
    assert create["Parameters"] == [{"ParameterKey": "Env", "ParameterValue": "dev"}]
    assert set(create["Capabilities"]) == {"CAPABILITY_IAM", "CAPABILITY_NAMED_IAM", "CAPABILITY_AUTO_EXPAND"}
    assert [e.status for e in seen] == ["CREATE_IN_PROGRESS", "CREATE_COMPLETE", "CREATE_COMPLETE"]
    assert seen[0].reason == "User Initiated" and seen[1].reason is None
    assert (out.status, out.changed, out.ok, out.missing) == ("CREATE_COMPLETE", True, False, 1)
    assert {r.logical: r.state for r in out.resources} == {
        "Jobs": "exists",
        "Files": "missing",
        "Url": "known gap",
        "Handle": "not checked",
    }
    assert notes == []


def test_a_stack_with_every_resource_there_is_ok(monkeypatch):
    cfn = Cfn(resources=RESOURCES[:1], outputs=[{"OutputKey": "Url", "OutputValue": QUEUE_URL}])
    services(monkeypatch, cfn, **there())
    out = svc.deploy(9297, "app", "{}", {})
    assert out.ok and out.missing == 0 and out.resources[0].state == "exists"
    assert "Parameters" not in next(kw for op, kw in cfn.calls if op == "create_change_set")


def test_update_does_not_repeat_old_events(monkeypatch):
    cfn = Cfn("CREATE_COMPLETE", final="UPDATE_COMPLETE", resources=RESOURCES[:1])
    services(monkeypatch, cfn, **there())
    seen = []
    out = svc.deploy(9297, "app", "{}", {}, on_event=seen.append)
    assert next(kw for op, kw in cfn.calls if op == "create_change_set")["ChangeSetType"] == "UPDATE"
    assert [e.id for e in seen] == ["e1", "e2", "e3"]  # e0 was there before
    assert (out.status, out.changed, out.ok) == ("UPDATE_COMPLETE", True, True)


def test_no_changes_executes_nothing(monkeypatch):
    cfn = Cfn("CREATE_COMPLETE", changes=False, resources=RESOURCES[:1])
    services(monkeypatch, cfn, **there())
    out = svc.deploy(9297, "app", "{}", {})
    assert "execute_change_set" not in cfn.ops()
    delete = next(kw for op, kw in cfn.calls if op == "delete_change_set")
    assert delete["StackName"] == "app" and delete["ChangeSetName"].startswith("awsemu-")
    assert (out.status, out.changed, out.ok) == ("CREATE_COMPLETE", False, True)
    assert out.resources[0].state == "exists"  # still checked


def test_a_stack_that_rolls_back_is_not_ok_and_is_not_verified(monkeypatch):
    cfn = Cfn(final="ROLLBACK_COMPLETE")
    services(monkeypatch, cfn, **there())
    out = svc.deploy(9297, "app", "{}", {})
    assert (out.status, out.ok, out.resources) == ("ROLLBACK_COMPLETE", False, [])
    assert out.reason == "The following resource(s) failed to create: [Files]. "


def test_a_rolled_back_stack_is_deleted_before_creating_it_again(monkeypatch):
    cfn = Cfn("ROLLBACK_COMPLETE", resources=RESOURCES[:1])
    services(monkeypatch, cfn, **there())
    notes = []
    out = svc.deploy(9297, "app", "{}", {}, on_note=notes.append)
    assert cfn.deleted == ["app"]
    assert next(kw for op, kw in cfn.calls if op == "create_change_set")["ChangeSetType"] == "CREATE"
    assert out.ok and "ROLLBACK_COMPLETE" in notes[0]


def test_a_failed_change_set_is_an_error_and_leaves_no_empty_stack(monkeypatch):
    cfn = Cfn()
    cfn.responses["describe_change_set"] = lambda **kw: {
        "ChangeSetName": "x",
        "Status": "FAILED",
        "StatusReason": "Template format error: Unrecognized resource types: [AWS::Nope::Thing]",
    }
    services(monkeypatch, cfn)
    with pytest.raises(svc.StackError, match="Unrecognized resource types"):
        svc.deploy(9297, "app", "{}", {})
    assert cfn.deleted == ["app"] and "execute_change_set" not in cfn.ops()


def test_a_stack_in_progress_is_not_deployed_over(monkeypatch):
    services(monkeypatch, Cfn("UPDATE_IN_PROGRESS"))
    with pytest.raises(svc.StackError, match="UPDATE_IN_PROGRESS"):
        svc.deploy(9297, "app", "{}", {})


def test_a_change_set_that_never_gets_ready_times_out(monkeypatch):
    cfn = Cfn()
    cfn.responses["describe_change_set"] = lambda **kw: {"ChangeSetName": "x", "Status": "CREATE_PENDING"}
    services(monkeypatch, cfn)
    with pytest.raises(svc.StackError, match="wasn't ready"):
        svc.deploy(9297, "app", "{}", {}, timeout=0)


# --------------------------------------------------------------------------- verify


def test_a_failing_lookup_is_not_checked_not_missing(monkeypatch):
    sqs = FakeClient(get_queue_attributes=lambda **kw: (_ for _ in ()).throw(err("AccessDenied", "GetQueueAttributes")))
    services(monkeypatch, Cfn(resources=RESOURCES[:1]), sqs=sqs)
    (r,) = svc.verify(9297, "app")
    assert r.state == "not checked" and "AccessDenied" in r.note


def test_a_type_without_a_physical_id_is_not_checked(monkeypatch):
    services(monkeypatch, Cfn(resources=[resource("Jobs", "AWS::SQS::Queue", None)]))
    (r,) = svc.verify(9297, "app")
    assert r.state == "not checked"


class Recorder:
    """A client that answers anything and keeps the operation and arguments it was asked."""

    def __init__(self):
        self.asked = []

    def __getattr__(self, op):
        def call(**kwargs):
            self.asked.append((op, kwargs))
            return {"logGroups": [{"logGroupName": "x"}], **META}

        return call


@pytest.mark.parametrize("rtype", sorted(svc.CHECKS))
def test_each_check_asks_botocore_s_operation_with_its_arguments(rtype):
    import botocore.session
    from botocore import xform_name

    service, check = svc.CHECKS[rtype]
    rec = Recorder()
    assert check(rec, "x") is not None
    ((op, kwargs),) = rec.asked
    model = botocore.session.get_session().get_service_model(service)
    ops = {xform_name(n): n for n in model.operation_names}
    assert op in ops, f"{service} has no operation {op}"
    members = model.operation_model(ops[op]).input_shape.members
    assert set(kwargs) <= set(members)


def test_a_log_group_with_only_a_longer_name_is_missing(monkeypatch):
    logs = FakeClient(describe_log_groups={"logGroups": [{"logGroupName": "/app/logs-old"}]})
    services(monkeypatch, Cfn(resources=[resource("G", "AWS::Logs::LogGroup", "/app/logs")]), logs=logs)
    assert svc.verify(9297, "app")[0].state == "missing"


def test_known_missing_types_are_all_namespaced_resource_types():
    assert all(t.count("::") == 2 and t.startswith("AWS::") for t in svc.KNOWN_MISSING)
    assert svc.KNOWN_MISSING_ON[0].isdigit()


# --------------------------------------------------------------------------- events, outputs, stacks


def test_events_oldest_first():
    cfn = Cfn("CREATE_COMPLETE")
    cfn.add("Jobs", "AWS::SQS::Queue", "CREATE_FAILED", "boom")
    found = svc.events(cfn, "app")
    assert [(e.id, e.resource, e.status, e.reason) for e in found] == [
        ("e0", "app", "CREATE_COMPLETE", None),
        ("e1", "Jobs", "CREATE_FAILED", "boom"),
    ]
    assert found[0].time == "2026-12-02T09:00:00+00:00"


def test_events_of_no_stack():
    with pytest.raises(UsageError, match="no stack nope"):
        svc.events(Cfn("CREATE_COMPLETE"), "nope")


def test_follow_stops_when_the_operation_ends():
    cfn = Cfn("CREATE_COMPLETE", final="UPDATE_COMPLETE")
    cfn.kind = "UPDATE"
    cfn.execute()
    sleeps = []
    got = list(svc.follow(cfn, "app", sleep=sleeps.append))
    assert [e.status for e in got] == ["CREATE_COMPLETE", "UPDATE_IN_PROGRESS", "CREATE_COMPLETE", "UPDATE_COMPLETE"]
    assert len(sleeps) == 1  # one look still showed it in progress


def test_follow_of_a_finished_stack_prints_its_events_and_returns():
    cfn = Cfn("CREATE_COMPLETE")
    assert [e.id for e in svc.follow(cfn, "app", sleep=lambda s: pytest.fail("slept"))] == ["e0"]


def test_follow_gives_up_after_the_timeout():
    cfn = Cfn("UPDATE_IN_PROGRESS")
    with pytest.raises(svc.StackError, match="still in progress"):
        list(svc.follow(cfn, "app", timeout=0, sleep=lambda s: None))


def test_outputs():
    outputs = [
        {"OutputKey": "Url", "OutputValue": QUEUE_URL, "Description": "the queue"},
        {"OutputKey": "Arn", "OutputValue": "arn:aws:sqs:us-east-1:0:jobs"},
    ]
    found = svc.outputs(Cfn("CREATE_COMPLETE", outputs=outputs), "app")
    assert [(o.key, o.value, o.description) for o in found] == [
        ("Url", QUEUE_URL, "the queue"),
        ("Arn", "arn:aws:sqs:us-east-1:0:jobs", ""),
    ]
    assert svc.outputs(Cfn("CREATE_COMPLETE"), "app") == []


def test_stacks_leave_out_the_deleted_ones():
    gone = {"StackId": "id2", "StackName": "old", "CreationTime": T0, "StackStatus": "DELETE_COMPLETE"}
    live = Cfn("CREATE_COMPLETE").stacks_page()["Stacks"][0]
    fake = FakeClient(describe_stacks={"Stacks": [live, gone]})
    assert [(s.name, s.status, s.created) for s in svc.stacks(fake)] == [
        ("app", "CREATE_COMPLETE", "2026-12-02T09:00:00+00:00")
    ]
    assert svc.names(fake) == ["app"]


def test_describe_by_arn(monkeypatch):
    services(monkeypatch, Cfn("CREATE_COMPLETE"))
    got = svc.describe(parse_arn(STACK_ID), 9297, STACK_ID)
    assert got["StackName"] == "app" and got["Resources"] == RESOURCES
    other = "arn:aws:cloudformation:us-east-1:000000000000:changeSet/cs/1"
    with pytest.raises(UsageError, match="no stack in"):
        svc.describe(parse_arn(other), 9297, other)


def test_delete_waits_until_the_stack_is_gone():
    cfn = Cfn("CREATE_COMPLETE")
    svc.delete(cfn, "app")
    assert cfn.deleted == ["app"]
    with pytest.raises(UsageError, match="no stack"):
        svc.delete(cfn, "app")


# --------------------------------------------------------------------------- the command


def test_deploy_command_prints_events_the_table_and_the_warning(runner, monkeypatch, running, tmp_path):
    services(monkeypatch, Cfn(), **there())
    template = tmp_path / "app.yaml"
    template.write_text("Resources: {}\n")
    result = runner.invoke(cli, ["stack", "deploy", str(template), "--param", "Env=dev"])
    assert result.exit_code == 1, result.output
    out = result.output
    assert "CREATE_IN_PROGRESS" in out and "User Initiated" in out
    assert "app: CREATE_COMPLETE" in out
    assert "Files" in out and "missing" in out and "known gap" in out
    assert "app says CREATE_COMPLETE but 1 resource(s) don't exist: Files" in out
    assert "docs/seeds.md" in out and "Url:" in out and svc.GAP in out


def test_deploy_command_succeeds_when_everything_is_there(runner, monkeypatch, running, tmp_path):
    services(monkeypatch, Cfn("CREATE_COMPLETE", changes=False, resources=RESOURCES[:1]), **there())
    template = tmp_path / "app.json"
    template.write_text("{}")
    result = runner.invoke(cli, ["stack", "deploy", str(template), "--name", "app"])
    assert result.exit_code == 0, result.output
    assert "No changes" in result.output and "exists" in result.output


def test_deploy_command_fails_with_the_stack_reason(runner, monkeypatch, running, tmp_path):
    services(monkeypatch, Cfn(final="ROLLBACK_COMPLETE"))
    template = tmp_path / "app.yaml"
    template.write_text("{}")
    result = runner.invoke(cli, ["stack", "deploy", str(template), "--name", "app"])
    assert result.exit_code == 1
    assert "app: ROLLBACK_COMPLETE" in result.output and "[Files]" in result.output


def test_deploy_command_json(runner, monkeypatch, running, tmp_path):
    services(monkeypatch, Cfn(), **there())
    template = tmp_path / "app.yaml"
    template.write_text("{}")
    result = runner.invoke(cli, ["stack", "deploy", str(template), "--name", "app", "--json"])
    assert result.exit_code == 1
    data = json.loads(result.output)  # no events in the way
    assert data["stack"] == "app" and data["missing"] == 1 and data["ok"] is False
    assert data["resources"][1] == {
        "logical": "Files",
        "type": "AWS::S3::Bucket",
        "physical": "files",
        "state": "missing",
    }
    assert "reason" not in data


def test_deploy_command_needs_key_value_params(runner, monkeypatch, running, tmp_path):
    template = tmp_path / "app.yaml"
    template.write_text("{}")
    result = runner.invoke(cli, ["stack", "deploy", str(template), "--param", "Env"])
    assert result.exit_code == 2 and "KEY=VALUE" in result.output


def test_ls_events_outputs_rm_commands(runner, monkeypatch, running):
    outputs = [{"OutputKey": "Url", "OutputValue": QUEUE_URL, "Description": "the queue"}]
    cfn = Cfn("CREATE_COMPLETE", outputs=outputs)
    monkeypatch.setattr("awsemu.commands.stack.client", lambda service, port: cfn)
    ls = runner.invoke(cli, ["stack", "ls"])
    assert "app" in ls.output and "CREATE_COMPLETE" in ls.output and "2026-12-02 09:00:00" in ls.output
    assert "CREATE_COMPLETE" in runner.invoke(cli, ["stack", "events", "app", "--follow"]).output
    assert QUEUE_URL in runner.invoke(cli, ["stack", "outputs", "app"]).output
    gone = runner.invoke(cli, ["stack", "rm", "app", "--yes"])
    assert gone.exit_code == 0 and "deleted app" in gone.output and cfn.deleted == ["app"]
    assert "No stacks" in runner.invoke(cli, ["stack", "ls"]).output
    assert runner.invoke(cli, ["stack", "outputs", "app"]).exit_code == 2
