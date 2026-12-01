"""Process helpers: liveness, detached launch, stop, startup wait, log tail and stale-file cleanup."""

from __future__ import annotations

import atexit
import os
import signal
import subprocess
from pathlib import Path
from typing import Any

from . import health, logs, waiting
from .paths import InstanceFiles

IS_WINDOWS = os.name == "nt"


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if IS_WINDOWS:  # pragma: no cover - windows only
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True
        )
        return f'"{pid}"' in result.stdout
    _reap(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _reap(pid: int) -> None:
    """Collect a zombie child if we happen to be its parent."""
    if IS_WINDOWS:  # pragma: no cover
        return
    try:
        os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        pass


def tail(path: Path, lines: int = 20) -> list[str]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        return fh.readlines()[-lines:]


INSTANCE_FILE_NAMES = ("config", "emulator_credentials", "ca.pem", "truststore.p12")


def cleanup_instance_files(port: int) -> bool:
    """Remove files a stopped emulator left behind. Returns True if anything was removed.

    Only touches the documented files, and only when nothing listens on the port.
    """
    files = InstanceFiles(port)
    if not files.dir.is_dir() or health.port_open(port):
        return False
    removed = False
    for name in INSTANCE_FILE_NAMES:
        path = files.dir / name
        if path.exists():
            path.unlink()
            removed = True
    try:
        files.dir.rmdir()
    except OSError:
        pass  # not empty: something else lives there, leave it alone
    return removed


def _popen_detached(
    cmd: list[str], log_file: Path, append: bool = False, env: dict[str, str] | None = None
) -> subprocess.Popen[Any]:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a" if append else "w", encoding="utf-8") as fh:
        kwargs: dict[str, Any] = {"stdout": fh, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL, "env": env}
        if IS_WINDOWS:  # pragma: no cover
            # Own process group, so Ctrl+Break can be sent to it (and only to it).
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
        else:
            kwargs["start_new_session"] = True
        proc = subprocess.Popen(cmd, **kwargs)
    _DETACHED.append(proc)  # outlives this function on purpose: don't warn when the object goes
    return proc


# Background processes awsemu started and left running (the emulator, the proxy). Holding
# them keeps Python from warning "subprocess is still running" when the Popen is collected.
_DETACHED: list[subprocess.Popen[Any]] = []


@atexit.register
def _forget_detached() -> None:
    """Reap the ones that ended; the others keep running after awsemu exits, on purpose."""
    for proc in _DETACHED:
        if proc.poll() is None:
            proc.returncode = 0  # detached: not ours to wait for (silences Popen.__del__)
    _DETACHED.clear()


def _wait_for_startup(log_file: Path, proc: subprocess.Popen[Any], timeout: float) -> dict[str, Any] | None:
    """Wait for the ``emulator server information`` line (used with ``-p 0``)."""

    def started() -> dict[str, Any] | None:
        if log_file.exists():
            info = logs.find_startup(tail(log_file, 200))
            if info:
                return info
        if proc.poll() is not None:
            return {}  # it exited: stop waiting, and report nothing
        return None

    return waiting.poll(started, timeout=timeout) or None


def _port_from_url(url: str) -> int | None:
    try:
        return int(url.rsplit(":", 1)[1].split("/", 1)[0])
    except (IndexError, ValueError):
        return None


def _send_stop(pid: int, force: bool) -> None:
    if IS_WINDOWS:  # pragma: no cover - windows only
        if force:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            # The process was started in its own group; Ctrl+Break is the closest
            # thing to SIGTERM that can be delivered to it.
            os.kill(pid, signal.CTRL_BREAK_EVENT)  # type: ignore[attr-defined]
        return
    os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)


def _wait_gone(pid: int, timeout: float) -> bool:
    return waiting.until(lambda: not pid_alive(pid), timeout=timeout)
