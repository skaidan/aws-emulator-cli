"""RDS and ElastiCache (listing and describe only) with fakes shaped like botocore's model."""

from datetime import datetime

import pytest
from botocore.exceptions import ClientError

from awsemu.arns import parse_arn
from awsemu.errors import RuntimeErrorWithHint, UsageError
from awsemu.services import elasticache, rds
from tests.test_ecr import conforms
from tests.test_services import FakeClient

RDS = "arn:aws:rds:us-east-1:000000000000"
CACHE = "arn:aws:elasticache:us-east-1:000000000000"
WHEN = datetime(2026, 12, 2, 19, 49)


def not_found(code, op):
    return ClientError({"Error": {"Code": code, "Message": "not found"}}, op)


class Fake(FakeClient):
    """Every answer is checked against botocore's model; ``found`` maps an operation to what it knows by id."""

    service = ""

    def __init__(self, items, param, **more):
        self.paged = []

        def answer(op, key, field, code):
            def describe(**kw):
                wanted = kw.get(param[op])
                rows = [r for r in items[op] if wanted in (None, r[field])]
                if wanted and not rows:
                    raise not_found(code, op)
                return {key: rows}

            return describe

        super().__init__(**{**{op: answer(op, *spec) for op, spec in self.operations.items()}, **more})

    operations: dict = {}

    def get_paginator(self, op):
        self.paged.append(op)
        paginator = super().get_paginator(op)
        pages = paginator.paginate

        def paginate(**kw):
            self.calls.append((op, kw))
            return (conforms(self.service, op, page) for page in pages(**kw))

        paginator.paginate = paginate
        return paginator


def instance(name, engine="postgres", status="available"):
    return {
        "DBInstanceIdentifier": name,
        "DBInstanceClass": "db.t3.micro",
        "Engine": engine,
        "DBInstanceStatus": status,
        "Endpoint": {"Address": "127.0.0.1", "Port": 39923, "HostedZoneId": "Z2R2ITUGPM61AM"},
        "EngineVersion": "18.3",
        "InstanceCreateTime": WHEN,
        "DBInstanceArn": f"{RDS}:db:{name}",
    }


def db_cluster(name):
    return {
        "DBClusterIdentifier": name,
        "Engine": "aurora-postgresql",
        "EngineVersion": "17.9",
        "Status": "available",
        "Endpoint": f"{name}.cluster-x.us-east-1.rds.localhost",
        "Port": 43151,
        "DBClusterArn": f"{RDS}:cluster:{name}",
    }


class Rds(Fake):
    service = "rds"
    operations = {
        "describe_db_instances": ("DBInstances", "DBInstanceIdentifier", "DBInstanceNotFound"),
        "describe_db_clusters": ("DBClusters", "DBClusterIdentifier", "DBClusterNotFoundFault"),
    }

    def __init__(self, instances=(), clusters=()):
        param = {"describe_db_instances": "DBInstanceIdentifier", "describe_db_clusters": "DBClusterIdentifier"}
        items = {"describe_db_instances": list(instances), "describe_db_clusters": list(clusters)}
        super().__init__(items, param)


def cache_cluster(name, engine="redis"):
    return {
        "CacheClusterId": name,
        "Engine": engine,
        "EngineVersion": "7.1.0",
        "CacheClusterStatus": "available",
        "CacheNodeType": "cache.t3.micro",
        "NumCacheNodes": 1,
        "CacheNodes": [{"CacheNodeId": "0001", "Endpoint": {"Address": "127.0.0.1", "Port": 46009}}],
        "ARN": f"{CACHE}:cluster:{name}",
    }


def group(name):
    return {
        "ReplicationGroupId": name,
        "Description": "d",
        "Status": "available",
        "MemberClusters": [f"{name}-001"],
        "ARN": f"{CACHE}:replicationgroup:{name}",
    }


def serverless(name):
    return {
        "ServerlessCacheName": name,
        "Status": "available",
        "Engine": "redis",
        "Endpoint": {"Address": "127.0.182.111", "Port": 46703},
        "ARN": f"{CACHE}:serverlesscache:{name}",
    }


class Cache(Fake):
    service = "elasticache"
    operations = {
        "describe_cache_clusters": ("CacheClusters", "CacheClusterId", "CacheClusterNotFound"),
        "describe_replication_groups": ("ReplicationGroups", "ReplicationGroupId", "ReplicationGroupNotFoundFault"),
        "describe_serverless_caches": ("ServerlessCaches", "ServerlessCacheName", "ServerlessCacheNotFoundFault"),
    }

    def __init__(self, clusters=(), groups=(), caches=()):
        param = {
            "describe_cache_clusters": "CacheClusterId",
            "describe_replication_groups": "ReplicationGroupId",
            "describe_serverless_caches": "ServerlessCacheName",
        }
        items = {
            "describe_cache_clusters": list(clusters),
            "describe_replication_groups": list(groups),
            "describe_serverless_caches": list(caches),
        }
        super().__init__(items, param)


@pytest.fixture
def rds_fake(monkeypatch):
    f = Rds([instance("pg1"), instance("my1", "mysql")], [db_cluster("cl1")])
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    return f


@pytest.fixture
def cache_fake(monkeypatch):
    f = Cache([cache_cluster("r1"), cache_cluster("m1", "memcached")], [group("rg1")], [serverless("sl1")])
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: f)
    return f


def test_rds_names_list_instances_then_clusters_marked(rds_fake):
    assert rds.names(rds_fake) == ["pg1", "my1", "cluster:cl1"]
    assert rds.names(Rds()) == []
    assert rds.SERVICE.watch(rds_fake) == {("db-instance", n): None for n in ["pg1", "my1", "cluster:cl1"]}
    assert rds.SERVICE.completions["db-instance"](rds_fake, "")[0] == "pg1"


def test_rds_details_and_describe_by_arn(rds_fake):
    got = rds.details(9297, "pg1")
    assert got["Engine"] == "postgres" and got["Endpoint"]["Port"] == 39923 and "ResponseMetadata" not in got
    assert rds.details(9297, "cluster:cl1")["Engine"] == "aurora-postgresql"
    assert rds.describe(parse_arn(f"{RDS}:db:my1"), 9297, "")["Engine"] == "mysql"
    assert rds.describe(parse_arn(f"{RDS}:cluster:cl1"), 9297, "")["DBClusterIdentifier"] == "cl1"
    with pytest.raises(UsageError):
        rds.describe(parse_arn(f"{RDS}:snapshot:s1"), 9297, "x")
    with pytest.raises(RuntimeErrorWithHint, match="no RDS instance 'nope'"):
        rds.details(9297, "nope")
    with pytest.raises(RuntimeErrorWithHint, match="no RDS cluster 'nope'"):
        rds.details(9297, "cluster:nope")


def test_rds_other_errors_are_not_called_not_found(monkeypatch):
    denied = Rds()
    denied.responses["describe_db_instances"] = lambda **kw: (_ for _ in ()).throw(not_found("AccessDenied", "x"))
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: denied)
    with pytest.raises(ClientError):
        rds.details(9297, "pg1")


def test_elasticache_names_mark_groups_and_serverless_caches(cache_fake):
    expected = ["r1", "m1", "replicationgroup:rg1", "serverlesscache:sl1"]
    assert elasticache.names(cache_fake) == expected
    assert elasticache.SERVICE.watch(cache_fake) == {("cache-cluster", n): None for n in expected}
    assert elasticache.SERVICE.completions["cache-cluster"](cache_fake, "")[-1] == "serverlesscache:sl1"


def test_elasticache_details_and_describe_by_arn(cache_fake):
    assert elasticache.details(9297, "r1")["Engine"] == "redis"
    assert elasticache.details(9297, "replicationgroup:rg1")["MemberClusters"] == ["rg1-001"]
    assert elasticache.details(9297, "serverlesscache:sl1")["Endpoint"]["Port"] == 46703
    assert elasticache.describe(parse_arn(f"{CACHE}:cluster:m1"), 9297, "")["Engine"] == "memcached"
    assert elasticache.describe(parse_arn(f"{CACHE}:replicationgroup:rg1"), 9297, "")["Status"] == "available"
    assert elasticache.describe(parse_arn(f"{CACHE}:serverlesscache:sl1"), 9297, "")["Engine"] == "redis"
    with pytest.raises(UsageError):
        elasticache.describe(parse_arn(f"{CACHE}:user:u1"), 9297, "x")
    with pytest.raises(RuntimeErrorWithHint, match="no ElastiCache replicationgroup 'nope'"):
        elasticache.details(9297, "replicationgroup:nope")
    with pytest.raises(RuntimeErrorWithHint, match="no ElastiCache cluster 'nope'"):
        elasticache.details(9297, "nope")


def test_every_operation_awsemu_calls_exists_in_botocore_with_those_arguments(rds_fake, cache_fake, monkeypatch):
    import botocore.session
    from botocore import xform_name

    fakes = {"rds": rds_fake, "elasticache": cache_fake}
    monkeypatch.setattr("awsemu.clients.client", lambda service, port: fakes[service])

    rds.names(rds_fake)
    rds.details(9297, "pg1")
    rds.details(9297, "cluster:cl1")
    elasticache.names(cache_fake)
    for name in ("r1", "replicationgroup:rg1", "serverlesscache:sl1"):
        elasticache.details(9297, name)
    sess = botocore.session.get_session()
    for service, f in (("rds", rds_fake), ("elasticache", cache_fake)):
        model = sess.get_service_model(service)
        ops = {xform_name(n): n for n in model.operation_names}
        client = sess.create_client(service, region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b")
        assert set(f.paged) == set(f.operations)
        for op, kwargs in f.calls:
            assert op in ops, f"{service} has no operation {op}"
            assert set(kwargs) <= set(model.operation_model(ops[op]).input_shape.members)
        assert all(client.can_paginate(op) for op in f.paged)
