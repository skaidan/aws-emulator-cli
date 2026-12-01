"""The public Python surface (docs/scripting.md, docs/deprecations.md): a move or rename must not drop it."""

import importlib
import importlib.metadata

import pytest

API = [
    "add_faults",
    "calls",
    "clear_faults",
    "env",
    "faults",
    "restart",
    "restore_snapshot",
    "save_snapshot",
    "seed",
    "set_faults",
    "snapshots",
    "start",
    "start_proxy",
    "stop",
    "stop_proxy",
]
FIXTURES = ["aws_emulator", "aws_emulator_fresh", "aws_faults", "aws_calls", "aws_proxy", "aws_cognito_user"]
OPTIONS = ["--awsemu-seed", "--awsemu-port", "--awsemu-reuse", "--awsemu-docker", "--awsemu-proxy"]
INI = ["awsemu_seed", "awsemu_port", "awsemu_reuse", "awsemu_mode", "awsemu_proxy"]
EMULATOR = ["port", "seed_path", "started_here", "mode", "endpoint_url", "env", "client", "apply_seed", "reset"]
COGNITO_USER = ["email", "password", "pool_id", "client_id", "id_token", "access_token"]
PROXY = ["endpoint_url", "ca", "env", "add", "set", "clear", "rules", "calls", "operations", "errors", "client"]


def test_api_names():
    api = importlib.import_module("awsemu.api")
    assert sorted(api.__all__) == API
    for name in API:
        assert callable(getattr(api, name)), name


def test_plugin_fixtures_and_entry_point():
    plugin = importlib.import_module("awsemu.pytest_plugin")
    for name in FIXTURES:
        assert hasattr(plugin, name), name
    group = importlib.metadata.entry_points(group="pytest11")
    if not any(ep.value == "awsemu.pytest_plugin" for ep in group):
        pytest.skip("awsemu isn't installed with its entry points")


def test_plugin_options():
    plugin = importlib.import_module("awsemu.pytest_plugin")
    options, ini = [], []

    class Group:
        def addoption(self, *names, **_):
            options.extend(names)

    class Parser:
        def getgroup(self, *_):
            return Group()

        def addini(self, name, *_, **__):
            ini.append(name)

    plugin.pytest_addoption(Parser())
    assert sorted(options) == sorted(OPTIONS)
    assert sorted(ini) == sorted(INI)


def test_plugin_objects():
    plugin = importlib.import_module("awsemu.pytest_plugin")
    for name in EMULATOR:
        assert hasattr(plugin.Emulator, name) or name in plugin.Emulator.__dataclass_fields__, name
    for name in PROXY:
        assert hasattr(plugin.ProxyHandle, name), name
    assert list(plugin.CognitoUser.__dataclass_fields__) == COGNITO_USER


def test_containers_import_needs_no_docker():
    pytest.importorskip("testcontainers.core.container")
    from awsemu.containers import AwsEmulatorContainer

    assert isinstance(AwsEmulatorContainer, type)
