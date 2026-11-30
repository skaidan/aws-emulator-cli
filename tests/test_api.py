"""awsemu.api: the public Python API, against the fake emulator."""

import pytest

from pathlib import Path

from awsemu import api, config, project, runtime, seeding
from awsemu import proxy as px
from awsemu.errors import RuntimeErrorWithHint
from awsemu.health import Health
from awsemu.faults import FaultError
from awsemu.paths import InstanceFiles
from awsemu.seed import Seed, SeedError


def test_start_env_stop(fake_binary, free_port):
    state = api.start(free_port, wait=15)
    try:
        assert isinstance(state, runtime.State) and state.port == free_port
        assert api.env(free_port)["AWS_ENDPOINT_URL"] == InstanceFiles(free_port).endpoint_url
        assert str(free_port) in api.env(free_port)["AWS_ENDPOINT_URL"]
    finally:
        stopped = api.stop(free_port)
    assert stopped is True
    assert api.stop(free_port) is False


def test_a_bad_seed_fails_before_starting(fake_binary, free_port, tmp_path):
    with pytest.raises(SeedError):
        api.start(free_port, seed=tmp_path / "missing.yaml")
    assert runtime.State.load(free_port) is None


def test_restore_of_a_missing_snapshot(isolated_home):
    with pytest.raises(RuntimeErrorWithHint, match="no snapshot 'nope'"):
        api.restore_snapshot("nope", 9400)
    assert api.snapshots() == []


def test_snapshot_round_trip(monkeypatch, isolated_home):
    monkeypatch.setattr("awsemu.seeding.export", lambda *a: ({"version": 1, "queues": [{"name": "jobs"}]}, ["note"]))
    saved = api.save_snapshot("ready", 9400)
    assert saved.counts == {"queues": 1} and saved.port == 9400
    assert [s.name for s in api.snapshots()] == ["ready"]
    with pytest.raises(RuntimeErrorWithHint, match="already exists"):
        api.save_snapshot("ready", 9400)
    api.save_snapshot("ready", 9400, force=True)


def test_without_a_proxy(isolated_home):
    with pytest.raises(RuntimeErrorWithHint, match="no proxy is running"):
        api.faults(9400)
    with pytest.raises(RuntimeErrorWithHint, match="no proxy is running"):
        api.add_faults("s3=throttle", port=9400)
    with pytest.raises(RuntimeErrorWithHint, match="no proxy is running"):
        api.env(9400, proxy=True)
    assert api.stop_proxy(9400) is False
    assert api.calls(9400) == []


def test_faults_through_the_admin_api(monkeypatch, isolated_home):
    sent = []
    monkeypatch.setattr(px, "running", lambda port: {"endpoint_url": "https://127.0.0.1:1", "ca": "ca.pem"})

    def admin(state, method, route, payload=None):
        sent.append((method, route, payload))
        return {"rules": [{"spec": r, "hits": 0} for r in (payload or {}).get("rules", [])]}

    monkeypatch.setattr(px, "admin", admin)
    assert api.add_faults("s3=throttle@10%", port=9400)[0]["spec"] == "s3=throttle@10%"
    assert api.set_faults(port=9400) == []
    api.clear_faults(9400)
    assert [s[0] for s in sent] == ["POST", "PUT", "DELETE"]
    assert api.env(9400, proxy=True)["AWS_ENDPOINT_URL"] == "https://127.0.0.1:1"
    with pytest.raises(FaultError):
        api.add_faults("nonsense", port=9400)


def test_start_applies_the_seed(fake_binary, free_port, tmp_path, monkeypatch):
    applied = []
    monkeypatch.setattr("awsemu.seeding.apply", lambda seed, port, say=None: applied.append(port) or seeding.Report())
    path = tmp_path / "seed.yaml"
    path.write_text("version: 1\n")
    try:
        api.start(free_port, seed=path, wait=15)
    finally:
        api.stop(free_port)
    assert applied == [free_port]


def test_a_failed_seed_raises_and_leaves_the_emulator(monkeypatch, isolated_home):
    report = seeding.Report()
    report.add("queue", "jobs", "failed", "boom")
    monkeypatch.setattr("awsemu.seeding.apply", lambda seed, port, say=None: report)
    monkeypatch.setattr(
        runtime, "start", lambda opts, wait: (runtime.State(9400, "native", 0, []), Health(9400, True, True, ""))
    )
    with pytest.raises(RuntimeErrorWithHint, match="queue jobs: boom"):
        api.start(9400, seed=Seed({"version": 1}, Path(".")))


def test_restart_keeps_the_previous_mode(monkeypatch, isolated_home):
    started = []
    monkeypatch.setattr(runtime.State, "load", classmethod(lambda cls, port: runtime.State(port, "docker", 0, [])))
    monkeypatch.setattr(runtime, "stop", lambda port, **kw: "stopped")
    monkeypatch.setattr("awsemu.health.wait_port_closed", lambda port, timeout=5.0: True)
    monkeypatch.setattr(
        runtime,
        "start",
        lambda opts, wait: (
            started.append(opts.mode) or (runtime.State(9400, opts.mode, 0, []), Health(9400, True, True, ""))
        ),
    )
    api.restart(9400)
    api.restart(9400, mode="native")
    assert started == ["docker", "native"]


def test_stop_on_stale_state_is_false(free_port):
    files = InstanceFiles(free_port)
    files.dir.mkdir(parents=True)
    (files.dir / "ca.pem").write_text("stale")
    assert api.stop(free_port) is False


def test_default_port_and_sdk_come_from_the_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "awsemu.toml").write_text('port = 9333\nsdk = ["node"]\n')
    project.clear_cache()
    env = api.env()
    assert "9333" in env["AWS_ENDPOINT_URL"] and "NODE_EXTRA_CA_CERTS" in env
    monkeypatch.setenv("AWSEMU_PORT", "9444")
    assert "9444" in api.env()["AWS_ENDPOINT_URL"]


def test_start_options_read_the_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "awsemu.toml").write_text('mode = "docker"\nauth = false\n')
    project.clear_cache()
    opts = config.start_options(9400)
    assert (opts.mode, opts.auth) == ("docker", False)
    assert config.start_options(9400, mode="native", extra_args=("-x",)).mode == "native"


def test_calls_last_zero_is_empty(isolated_home):
    files = px.ProxyFiles(9400)
    files.dir.mkdir(parents=True)
    files.calls.write_text('{"service": "s3"}\n')
    assert api.calls(9400) == [{"service": "s3"}]
    assert api.calls(9400, last=0) == []
