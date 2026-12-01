"""Start, stop and inspect AWS Emulator instances (native binary or Docker).

The emulator itself always runs in the foreground and has no subcommands, so
this module runs it in the background, remembers how (pid or container name)
and stops it cleanly: SIGTERM on Linux/macOS, Ctrl+Break on Windows. If the
emulator can't clean up after itself (forced stop, Windows), awsemu removes the
stale files it left in ``~/.aws/emulator/<port>/``.
"""

from __future__ import annotations

import json
import os
import platform
import shlex
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from collections.abc import Callable
from typing import Any, Literal, Protocol
from pathlib import Path

from . import errors, health
from .paths import CliFiles, InstanceFiles, cli_root, emulator_root

# Moved to processes.py and runtime_docker.py; imported here so ``awsemu.runtime.X`` keeps working,
# and so the code below (and tests that patch ``runtime.X``) look these names up on this module.
from .processes import (
    INSTANCE_FILE_NAMES as INSTANCE_FILE_NAMES,
    IS_WINDOWS as IS_WINDOWS,
    _forget_detached as _forget_detached,
    _popen_detached as _popen_detached,
    _port_from_url as _port_from_url,
    _reap as _reap,
    _send_stop as _send_stop,
    _wait_for_startup as _wait_for_startup,
    _wait_gone as _wait_gone,
    cleanup_instance_files as cleanup_instance_files,
    pid_alive as pid_alive,
    tail as tail,
)
from .runtime_docker import (
    CONTAINER_PREFIX as CONTAINER_PREFIX,
    DEFAULT_IMAGE as DEFAULT_IMAGE,
    DOCKERFILE_TEMPLATE as DOCKERFILE_TEMPLATE,
    PACKAGE_BASE as PACKAGE_BASE,
    build_image as build_image,
    detect_arch as detect_arch,
    docker_available as docker_available,
    docker_container_running as docker_container_running,
    docker_image_exists as docker_image_exists,
    dockerfile as dockerfile,
    list_cli_containers as list_cli_containers,
)

BINARY = "aws-emulator"


# Defined in errors.py; imported from here by much of the code (and by users' tests).
RuntimeErrorWithHint = errors.RuntimeErrorWithHint


def default_binary() -> str:
    """The emulator command: ``$AWSEMU_BINARY`` or ``aws-emulator``.

    ``AWSEMU_BINARY`` may include arguments, e.g. ``"/opt/emu/aws-emulator"`` or
    ``"python fake_emulator.py"``.
    """
    return os.environ.get("AWSEMU_BINARY") or BINARY


@dataclass
class StartOptions:
    port: int
    mode: str = "auto"  # auto | native | docker
    auth: bool = True
    telemetry: bool | None = None  # None = leave to env/config.toml
    idle_timeout: int | None = None
    image: str = DEFAULT_IMAGE
    memory: str = "2g"
    binary: str = field(default_factory=default_binary)
    extra_args: list[str] = field(default_factory=list)


@dataclass
class State:
    port: int
    mode: str
    started_at: float
    command: list[str]
    pid: int | None = None
    container: str | None = None
    log: str | None = None

    def save(self) -> None:
        files = CliFiles(self.port)
        files.dir.mkdir(parents=True, exist_ok=True)
        files.state.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, port: int) -> State | None:
        path = CliFiles(port).state
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(**data)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def clear(port: int) -> None:
        CliFiles(port).state.unlink(missing_ok=True)


# --------------------------------------------------------------------------- helpers


def split_binary(binary: str) -> list[str]:
    parts = shlex.split(binary, posix=not IS_WINDOWS)
    if IS_WINDOWS:  # shlex keeps the quotes with posix=False
        parts = [p[1:-1] if len(p) > 1 and p[0] == p[-1] == '"' else p for p in parts]
    return parts or [BINARY]


def binary_command(binary: str) -> list[str] | None:
    """Resolve ``binary`` to an argv prefix, or ``None`` if it can't be found."""
    parts = split_binary(binary)
    exe = shutil.which(parts[0])
    if exe is None:
        return None
    return [exe, *parts[1:]]


def native_available(binary: str | None = None) -> bool:
    return binary_command(binary or default_binary()) is not None


def resolve_mode(mode: str, binary: str | None = None) -> str:
    if mode in ("native", "docker"):
        return mode
    if mode != "auto":
        raise ValueError(f"unknown mode: {mode}")
    if native_available(binary):
        return "native"
    if docker_available():
        return "docker"
    raise RuntimeErrorWithHint(
        "Neither the 'aws-emulator' binary nor Docker was found.",
        "Install the Linux package (https://github.com/aws/aws-emulator), set "
        "AWSEMU_BINARY, or install Docker and run 'awsemu image build'.",
    )


def container_name(port: int) -> str:
    return f"{CONTAINER_PREFIX}{port}"


def emulator_args(opts: StartOptions) -> list[str]:
    """Options shared by the native binary and the container entrypoint."""
    args = ["-p", str(opts.port)]
    if not opts.auth:
        args += ["-a", "off"]
    if opts.telemetry is not None:
        args += ["-t", "on" if opts.telemetry else "off"]
    if opts.idle_timeout:
        args += ["--idle-timeout", str(opts.idle_timeout)]
    return args + list(opts.extra_args)


def native_command(opts: StartOptions) -> list[str]:
    prefix = binary_command(opts.binary) or split_binary(opts.binary)
    return [*prefix, *emulator_args(opts)]


def docker_command(opts: StartOptions, detach: bool = True, system: str | None = None) -> list[str]:
    """``docker run`` following the official "Getting started with Docker" recipe."""
    system = system or platform.system()
    port = opts.port
    cmd = [
        "docker",
        "run",
        "--rm",
        "--name",
        container_name(port),
        f"--memory={opts.memory}",
        f"--memory-swap={opts.memory}",
        "-p",
        f"127.0.0.1:{port}:{port}",
    ]
    cmd.insert(2, "-d" if detach else "-it")
    root = emulator_root()
    if system == "Windows":
        cmd += ["-v", f"{root}:/home/emulator/.aws/emulator"]
    else:
        home = str(Path(os.path.expanduser("~")))
        cmd += ["-e", f"HOME={home}", "-v", f"{root}:{root}"]
        if system == "Linux" and hasattr(os, "getuid"):
            cmd[2:2] = ["--user", f"{os.getuid()}:{os.getgid()}"]
    if opts.telemetry is False or os.environ.get("EMULATOR_TELEMETRY"):
        value = "off" if opts.telemetry is False else os.environ["EMULATOR_TELEMETRY"]
        cmd += ["-e", f"EMULATOR_TELEMETRY={value}"]
    cmd.append(opts.image)
    cmd += emulator_args(opts)
    return cmd


def log_path(port: int) -> Path:
    """Where the log of the instance on ``port`` is (also after it stopped)."""
    state = State.load(port)
    if state and state.log:
        return Path(state.log)
    return CliFiles(port).log


# --------------------------------------------------------------------------- lifecycle


def is_running(port: int) -> bool:
    state = State.load(port)
    if state and state.mode == "native" and state.pid:
        return pid_alive(state.pid)
    if state and state.mode == "docker" and state.container:
        return docker_container_running(state.container)
    return health.port_open(port)


Abort = Callable[[], "str | None"]
"""Why a starting emulator won't become healthy (it exited, its container stopped), or None."""


class Runtime(Protocol):
    """How one mode runs the emulator. :func:`start`, :func:`stop` and :func:`run_foreground`
    do what's common (ports, state, health) and call these; tests can register a fake in
    :data:`RUNTIMES`. Logs and files don't depend on the mode (``CliFiles``, ``InstanceFiles``)."""

    mode: str

    def launch(self, opts: StartOptions, wait: float) -> tuple[State, Abort]:
        """Start it in the background; ``State.port`` is 0 if the port couldn't be learnt."""

    def foreground_command(self, opts: StartOptions) -> list[str]:
        """The command that runs it attached to the terminal."""

    def stop(self, state: State, timeout: float, force: bool) -> str:
        """Stop it (the state is cleared by :func:`stop`); a human description of what happened."""


class Native:
    mode = "native"

    def launch(self, opts: StartOptions, wait: float) -> tuple[State, Abort]:
        if not native_available(opts.binary):
            raise RuntimeErrorWithHint(
                f"'{split_binary(opts.binary)[0]}' not found on PATH.",
                "Install the package, set AWSEMU_BINARY, or use '--docker'.",
            )
        random_port = opts.port == 0
        cmd = native_command(opts)
        log_file = cli_root() / "pending" / f"{time.time_ns()}.log" if random_port else CliFiles(opts.port).log
        proc = _popen_detached(cmd, log_file)
        port = opts.port

        def abort() -> str | None:
            code = proc.poll()
            return f"emulator exited with code {code}" if code is not None else None

        if random_port:
            info = _wait_for_startup(log_file, proc, wait)
            port = _port_from_url(str((info or {}).get("endpoint_url", ""))) or 0
            if not port:
                reason = abort() or "no startup line with endpoint_url in the log"
                state = State(
                    port=0, mode="native", started_at=time.time(), command=cmd, pid=proc.pid, log=str(log_file)
                )
                return state, lambda: reason
            final_log = CliFiles(port).log
            if not IS_WINDOWS:  # an open file can be renamed on POSIX
                final_log.parent.mkdir(parents=True, exist_ok=True)
                log_file.replace(final_log)
                log_file = final_log
        return State(
            port=port, mode="native", started_at=time.time(), command=cmd, pid=proc.pid, log=str(log_file)
        ), abort

    def foreground_command(self, opts: StartOptions) -> list[str]:
        return native_command(opts)

    def stop(self, state: State, timeout: float, force: bool) -> str:
        pid = state.pid or 0
        if not pid_alive(pid):
            return "was not running (cleaned up stale state)"
        _send_stop(pid, force)
        if not _wait_gone(pid, timeout):
            raise RuntimeErrorWithHint(
                f"pid {pid} is still running after {timeout:.0f}s.", "Try 'awsemu stop --force'."
            )
        # Give the port a moment to close before deciding the files are stale.
        health.wait_port_closed(state.port, timeout=1.0)
        return f"{'forced' if force else 'stopped'} pid {pid}"


class Docker:
    mode = "docker"

    def launch(self, opts: StartOptions, wait: float) -> tuple[State, Abort]:
        if opts.port == 0:
            raise RuntimeErrorWithHint(
                "Port 0 doesn't work with Docker: Docker can't forward a port chosen at startup.",
                "Pick a port with --port, or use --native.",
            )
        if not docker_available():
            raise RuntimeErrorWithHint("Docker not found on PATH.")
        if not docker_image_exists(opts.image):
            raise RuntimeErrorWithHint(
                f"Docker image '{opts.image}' not found.",
                "Build it once with 'awsemu image build' (AWS doesn't publish a prebuilt image).",
            )
        emulator_root().mkdir(parents=True, exist_ok=True)
        cmd = docker_command(opts, detach=True)
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeErrorWithHint(f"docker run failed: {result.stderr.strip()}")
        name = container_name(opts.port)
        # Keep a copy of the log on disk: with --rm, 'docker logs' is gone after a stop.
        log_file = CliFiles(opts.port).log
        _popen_detached(["docker", "logs", "-f", name], log_file)
        state = State(
            port=opts.port, mode="docker", started_at=time.time(), command=cmd, container=name, log=str(log_file)
        )
        return state, lambda: None if docker_container_running(name) else "container stopped"

    def foreground_command(self, opts: StartOptions) -> list[str]:
        emulator_root().mkdir(parents=True, exist_ok=True)
        return docker_command(opts, detach=False)

    def stop(self, state: State, timeout: float, force: bool) -> str:
        name = state.container or container_name(state.port)
        if docker_container_running(name):
            cmd = ["docker", "kill" if force else "stop"]
            if not force:
                cmd += ["-t", str(int(timeout))]
            subprocess.run(cmd + [name], capture_output=True, text=True)
        return f"stopped container {name}"


RUNTIMES: dict[str, Runtime] = {"native": Native(), "docker": Docker()}


def start(opts: StartOptions, wait: float = 30.0) -> tuple[State, health.Health]:
    """Start in the background. With ``opts.port == 0`` the OS picks the port (native only).

    Returns the saved state (``state.port`` is the real port) and the health result.
    """
    rt = RUNTIMES[resolve_mode(opts.mode, opts.binary)]
    if opts.port != 0 and health.port_open(opts.port):
        raise RuntimeErrorWithHint(
            f"Something is already listening on 127.0.0.1:{opts.port}.",
            "Run 'awsemu status --all' or pick another port with '--port'.",
        )
    state, abort = rt.launch(opts, wait)
    if not state.port:
        return state, health.Health(0, False, False, abort() or "the emulator didn't say which port it uses")
    state.save()
    status = health.wait_healthy(state.port, timeout=wait, abort=abort)
    if not status.healthy and abort():
        State.clear(state.port)
    return state, status


def run_foreground(opts: StartOptions) -> int:
    """Run attached to the terminal (Ctrl+C stops it cleanly)."""
    cmd = RUNTIMES[resolve_mode(opts.mode, opts.binary)].foreground_command(opts)
    try:
        return subprocess.call(cmd)
    except KeyboardInterrupt:
        return 130


def stop(port: int, timeout: float = 15.0, force: bool = False) -> str:
    """Stop the instance on ``port``. Returns a human description of what happened."""
    state = State.load(port)
    if state is None:
        name = container_name(port)
        if docker_available() and docker_container_running(name):
            state = State(port=port, mode="docker", started_at=0, command=[], container=name)
        elif health.port_open(port):
            raise RuntimeErrorWithHint(
                f"An emulator is listening on port {port} but wasn't started by awsemu.",
                "Stop it where it runs (Ctrl+C or SIGTERM).",
            )
        else:
            cleaned = cleanup_instance_files(port)
            return "not running" + (" (removed stale files)" if cleaned else "")
    what = RUNTIMES[state.mode].stop(state, timeout, force)
    State.clear(port)
    cleaned = cleanup_instance_files(port)
    if cleaned and state.mode == "native" and not what.startswith("was not running"):
        what += " (removed files it left behind)"
    return what


@dataclass
class Instance:
    """Everything we know about the instance on a port (``awsemu status``)."""

    port: int
    status: Literal["healthy", "unhealthy", "stopped"]
    detail: str
    endpoint: str
    mode: str
    """native, docker, external (running, not started by awsemu) or ``-``."""
    pid: int | None
    container: str | None
    uptime_seconds: float | None
    auth: bool | None
    files: str
    log: str | None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def instance_info(port: int) -> Instance:
    """Everything we know about the instance on ``port`` (for ``status``)."""
    state = State.load(port)
    files = InstanceFiles(port)
    h = health.check(port)
    detail = h.detail
    if state and not h.port_open and state.mode == "native" and state.pid and not pid_alive(state.pid):
        detail = "stale state: process is gone"
    return Instance(
        port=port,
        status=h.label,
        detail=detail,
        endpoint=files.endpoint_url,
        mode=state.mode if state else ("external" if h.port_open else "-"),
        pid=state.pid if state else None,
        container=state.container if state else None,
        uptime_seconds=round(time.time() - state.started_at, 1) if state and state.started_at else None,
        auth=files.auth_enabled() if files.exists() else None,
        files=str(files.dir),
        log=state.log if state else None,
    )
