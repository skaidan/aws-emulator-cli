"""``awsemu ecs`` with a fake ECS shaped like botocore's model (and the emulator's answers)."""

import json

import pytest
from botocore.exceptions import ClientError

from awsemu.arns import parse_arn
from awsemu.cli import cli
from awsemu.commands import ecs as cmd
from awsemu.errors import RuntimeErrorWithHint, UsageError
from awsemu.services import ecs as svc
from tests.test_ecr import conforms
from tests.test_services import FakeClient, patch_client

BASE = "arn:aws:ecs:us-east-1:000000000000"


def cluster(name, running=0, pending=0, services=0):
    return {
        "clusterArn": f"{BASE}:cluster/{name}",
        "clusterName": name,
        "status": "ACTIVE",
        "registeredContainerInstancesCount": 0,
        "runningTasksCount": running,
        "pendingTasksCount": pending,
        "activeServicesCount": services,
        "statistics": [],
        "tags": [],
    }


def service(cl, name, desired=1, running=0, pending=0, td="web:1"):
    return {
        "serviceArn": f"{BASE}:service/{cl}/{name}",
        "serviceName": name,
        "clusterArn": f"{BASE}:cluster/{cl}",
        "status": "ACTIVE",
        "desiredCount": desired,
        "runningCount": running,
        "pendingCount": pending,
        "launchType": "FARGATE",
        "taskDefinition": f"{BASE}:task-definition/{td}",
    }


def task(cl, tid, td="web:1", status="PENDING", group="service:web-svc"):
    return {
        "taskArn": f"{BASE}:task/{cl}/{tid}",
        "clusterArn": f"{BASE}:cluster/{cl}",
        "taskDefinitionArn": f"{BASE}:task-definition/{td}",
        "lastStatus": status,
        "desiredStatus": "RUNNING",
        "group": group,
        "launchType": "FARGATE",
    }


def missing_cluster(op):
    return ClientError({"Error": {"Code": "ClusterNotFoundException", "Message": "Cluster not found."}}, op)


class Ecs(FakeClient):
    """Clusters with their services and tasks; every answer is checked against botocore's model."""

    def __init__(self, clusters=(), services=None, tasks=None, **more):
        self.clusters = {c["clusterName"]: c for c in clusters}
        self.services = services or {}
        self.tasks = tasks or {}
        self.paged = []

        def need(name, op):
            if name not in self.clusters:
                raise missing_cluster(op)

        def describe_clusters(clusters):
            found, failures = [], []
            for ref in clusters:
                name = ref.rsplit("/", 1)[-1]
                if name in self.clusters:
                    found.append(self.clusters[name])
                else:
                    failures.append({"arn": f"{BASE}:cluster/{name}", "reason": "MISSING"})
            return {"clusters": found, "failures": failures}

        def list_services(cluster, **kw):
            need(cluster, "ListServices")
            return {"serviceArns": [s["serviceArn"] for s in self.services.get(cluster, [])]}

        def describe_services(cluster, services):
            assert len(services) <= 10, "DescribeServices takes 10 services at most"
            need(cluster, "DescribeServices")
            return {
                "services": [s for s in self.services.get(cluster, []) if s["serviceArn"] in services],
                "failures": [],
            }

        def list_tasks(cluster, **kw):
            need(cluster, "ListTasks")
            return {"taskArns": [t["taskArn"] for t in self.tasks.get(cluster, [])]}

        def describe_tasks(cluster, tasks):
            assert len(tasks) <= 100, "DescribeTasks takes 100 tasks at most"
            return {"tasks": [t for t in self.tasks.get(cluster, []) if t["taskArn"] in tasks], "failures": []}

        responses = {
            "list_clusters": lambda **kw: {"clusterArns": [c["clusterArn"] for c in self.clusters.values()]},
            "describe_clusters": describe_clusters,
            "list_services": list_services,
            "describe_services": describe_services,
            "list_tasks": list_tasks,
            "describe_tasks": describe_tasks,
        }
        super().__init__(**{**responses, **more})

    def get_paginator(self, op):
        self.paged.append(op)
        paginator = super().get_paginator(op)
        pages = paginator.paginate
        paginator.paginate = lambda **kw: (conforms("ecs", op, page) for page in pages(**kw))
        return paginator

    def __getattr__(self, op):
        call = super().__getattr__(op)

        def checked(**kwargs):
            return conforms("ecs", op, call(**kwargs))

        return checked


def call(f, op):
    return [kw for name, kw in f.calls if name == op]


@pytest.fixture
def ecs(monkeypatch, running):
    f = Ecs(
        [cluster("dev", services=1), cluster("prod", pending=2, services=1)],
        services={"dev": [service("dev", "web-svc", 2, 1, 1)], "prod": [service("prod", "api", 1, 0, 1, "api:3")]},
        tasks={"prod": [task("prod", "t1", "api:3", group="service:api"), task("prod", "t2", "api:3", "RUNNING")]},
    )
    patch_client(monkeypatch, cmd, f)
    return f


def test_ls_table(runner, ecs):
    out = runner.invoke(cli, ["ecs", "ls"]).output
    assert "dev" in out and "prod" in out and "web-svc" in out and "web:1" in out and "api:3" in out
    assert "t1" not in out  # tasks only with --cluster


def test_ls_json_has_services_and_counts_but_tasks_only_for_one_cluster(runner, ecs):
    data = json.loads(runner.invoke(cli, ["ecs", "ls", "--json"]).output)
    assert data == [
        {
            "name": "dev",
            "status": "ACTIVE",
            "running_tasks": 0,
            "pending_tasks": 0,
            "services": [
                {
                    "name": "web-svc",
                    "status": "ACTIVE",
                    "desired": 2,
                    "running": 1,
                    "pending": 1,
                    "task_definition": "web:1",
                }
            ],
            "tasks": [],
        },
        {
            "name": "prod",
            "status": "ACTIVE",
            "running_tasks": 0,
            "pending_tasks": 2,
            "services": [
                {
                    "name": "api",
                    "status": "ACTIVE",
                    "desired": 1,
                    "running": 0,
                    "pending": 1,
                    "task_definition": "api:3",
                }
            ],
            "tasks": [],
        },
    ]
    assert not call(ecs, "list_tasks")


def test_ls_one_cluster_adds_its_tasks(runner, ecs):
    data = json.loads(runner.invoke(cli, ["ecs", "ls", "--cluster", "prod", "--json"]).output)
    assert [c["name"] for c in data] == ["prod"]
    assert data[0]["tasks"] == [
        {
            "task": "t1",
            "task_definition": "api:3",
            "status": "PENDING",
            "desired_status": "RUNNING",
            "group": "service:api",
        },
        {
            "task": "t2",
            "task_definition": "api:3",
            "status": "RUNNING",
            "desired_status": "RUNNING",
            "group": "service:web-svc",
        },
    ]
    out = runner.invoke(cli, ["ecs", "ls", "--cluster", f"{BASE}:cluster/prod"]).output  # an ARN works too
    assert "prod: tasks" in out and "t1" in out and "PENDING" in out


def test_ls_one_cluster_without_services_or_tasks(runner, ecs):
    ecs.clusters["empty"] = cluster("empty")
    out = runner.invoke(cli, ["ecs", "ls", "--cluster", "empty"]).output
    assert "No services" in out and "No tasks" in out


def test_ls_unknown_cluster(runner, ecs):
    result = runner.invoke(cli, ["ecs", "ls", "--cluster", "nope"])
    assert result.exit_code == 1 and "no ECS cluster 'nope'" in result.output


def test_ls_empty(runner, monkeypatch, running):
    patch_client(monkeypatch, cmd, Ecs())
    assert "No clusters" in runner.invoke(cli, ["ecs", "ls"]).output


def test_services_and_tasks_are_asked_in_the_batches_ecs_accepts():
    many = [service("dev", f"s{i:02d}") for i in range(23)]
    f = Ecs([cluster("dev")], services={"dev": many}, tasks={"dev": [task("dev", f"t{i:03d}") for i in range(150)]})
    (out,) = svc.clusters(f, "dev")
    assert len(out.services) == 23 and len(out.tasks) == 150
    assert [len(kw["services"]) for kw in call(f, "describe_services")] == [10, 10, 3]
    assert [len(kw["tasks"]) for kw in call(f, "describe_tasks")] == [100, 50]


def test_names_details_and_describe(monkeypatch):
    f = Ecs([cluster("dev")], services={"dev": [service("dev", "web-svc")]}, tasks={"dev": [task("dev", "t1")]})
    assert svc.names(f) == ["dev"]
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    arn = f"{BASE}:cluster/dev"
    got = svc.describe(parse_arn(arn), 9297, arn)
    assert got["Cluster"]["clusterName"] == "dev" and got["Services"][0]["serviceName"] == "web-svc"
    assert got["Tasks"][0]["lastStatus"] == "PENDING"
    with pytest.raises(UsageError):
        svc.describe(parse_arn(f"{BASE}:service/dev/x"), 9297, "x")
    with pytest.raises(RuntimeErrorWithHint, match="no ECS cluster 'nope'"):
        svc.details(9297, "nope")


def test_every_operation_awsemu_calls_exists_in_botocore_with_those_arguments(monkeypatch):
    import botocore.session
    from botocore import xform_name

    f = Ecs([cluster("dev")], services={"dev": [service("dev", "web-svc")]}, tasks={"dev": [task("dev", "t1")]})
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    svc.clusters(f)
    svc.clusters(f, "dev")
    svc.details(9297, "dev")
    sess = botocore.session.get_session()
    model = sess.get_service_model("ecs")
    ops = {xform_name(n): n for n in model.operation_names}
    asked = {name for name, _ in f.calls}
    assert {"describe_clusters", "describe_services", "describe_tasks"} <= asked
    for name, kwargs in f.calls:
        assert name in ops, f"ecs has no operation {name}"
        assert set(kwargs) <= set(model.operation_model(ops[name]).input_shape.members)
    client = sess.create_client("ecs", region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b")
    assert {"list_clusters", "list_services", "list_tasks"} <= set(f.paged)
    assert all(client.can_paginate(op) for op in f.paged)
