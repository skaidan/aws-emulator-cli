"""The public Python API: start, stop, env, seed, snapshots, proxy, faults and calls as plain functions.

Everything in ``__all__`` is covered by the stability promise in docs/scripting.md; other
modules are internal. ``port`` defaults to what the CLI uses: ``$AWSEMU_PORT``, ``awsemu.toml``, 9297.
Failures raise :class:`awsemu.errors.AwsemuError` subclasses (message and ``hint``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from . import config, envvars, health, project, runtime, seeding
from . import faults as faultlib
from . import proxy as px
from . import seed as seedlib
from .errors import RuntimeErrorWithHint

__all__ = [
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

SeedSource = str | Path | seedlib.Seed


def _port(port: int | None) -> int:
    return project.default_port() if port is None else port


def _load(source: SeedSource) -> seedlib.Seed:
    return source if isinstance(source, seedlib.Seed) else seedlib.load_file(source)


def _check(report: seeding.Report) -> None:
    if report.failures:
        failed = "; ".join(
            f"{kind} {name}: {detail}" for kind, name, result, detail in report.rows if result == "failed"
        )
        raise RuntimeErrorWithHint(f"the seed failed to apply: {failed}")


def start(
    port: int | None = None,
    *,
    mode: str | None = None,
    auth: bool | None = None,
    telemetry: bool | None = None,
    idle_timeout: int | None = None,
    image: str | None = None,
    memory: str | None = None,
    extra_args: tuple[str, ...] | list[str] = (),
    wait: float = 30.0,
    seed: SeedSource | None = None,
) -> runtime.State:
    """Start an emulator, wait until it is healthy, then apply ``seed``.

    Unset options come from the environment, ``awsemu.toml`` or the defaults, like the CLI. If the seed
    fails the emulator stays running (call :func:`stop`) and a RuntimeErrorWithHint lists the failed rows.
    """
    loaded = None if seed is None else _load(seed)  # fail before starting anything
    opts = config.start_options(
        _port(port),
        mode=mode,
        auth=auth,
        telemetry=telemetry,
        idle_timeout=idle_timeout,
        image=image,
        memory=memory,
        extra_args=extra_args,
    )
    state, status = runtime.start(opts, wait=wait)
    if not status.healthy:
        raise RuntimeErrorWithHint(f"the emulator did not become healthy: {status.detail}", f"Log: {state.log}")
    if loaded is not None:
        _check(seeding.apply(loaded, state.port))
    return state


def stop(port: int | None = None, *, force: bool = False) -> bool:
    """Stop the proxy in front of the emulator and the emulator. True if the emulator was running."""
    port = _port(port)
    px.stop(port)
    return "not running" not in runtime.stop(port, force=force)


def restart(port: int | None = None, **start_kwargs: Any) -> runtime.State:
    """Stop and start again (the emulator's state is emptied); keeps the previous mode unless ``mode`` is given."""
    port = _port(port)
    if start_kwargs.get("seed") is not None:
        start_kwargs["seed"] = _load(start_kwargs["seed"])  # validate before stopping anything
    previous = runtime.State.load(port)
    if previous and start_kwargs.get("mode") is None:
        start_kwargs["mode"] = previous.mode
    runtime.stop(port)
    health.wait_port_closed(port, timeout=5.0)
    return start(port, **start_kwargs)


def env(port: int | None = None, *, proxy: bool = False) -> dict[str, str]:
    """The environment variables that point SDKs at the emulator (or at the running proxy with ``proxy``)."""
    port = _port(port)
    extras = project.sdk_extras()
    variables = envvars.emulator_env(port, extras)
    variables.update(envvars.sdk_env(port, proxy, extras)[0])
    return variables


def seed(source: SeedSource, port: int | None = None) -> seeding.Report:
    """Apply a seed file or ``Seed``; the report lists each resource's result (failures don't raise)."""
    return seeding.apply(_load(source), _port(port))


def save_snapshot(
    name: str, port: int | None = None, *, secrets: bool = True, force: bool = False, root: Path | None = None
) -> seeding.SavedSnapshot:
    """Save everything in the emulator as snapshot ``name``."""
    return seeding.save_snapshot(_port(port), name, root, secrets=secrets, force=force)


def restore_snapshot(
    name: str, port: int | None = None, *, reset: bool = True, root: Path | None = None
) -> seeding.Report:
    """Recreate snapshot ``name``: restart the emulator first (``reset``) or apply it on top of what is there."""
    port = _port(port)
    folder = seeding.snapshot_folder(root, name)
    if not (folder / "seed.yaml").is_file():
        raise RuntimeErrorWithHint(f"no snapshot '{name}' in {folder.parent}", "List them with: awsemu snapshot ls")
    loaded = seedlib.load_file(folder / "seed.yaml")
    if reset:
        restart(port)
    return seeding.apply(loaded, port)


def snapshots(root: Path | None = None) -> list[seeding.SavedSnapshot]:
    """The saved snapshots, by name."""
    return seeding.list_snapshots(root)


def start_proxy(
    port: int | None = None,
    *,
    listen: int | None = None,
    faults: tuple[str, ...] | list[str] | None = None,
    bodies: bool | None = None,
    tls: bool = True,
) -> dict[str, Any]:
    """Start the proxy in the background in front of the emulator (``listen`` 0: any free port).

    ``faults`` and ``bodies`` default to the project's. Returns the proxy's state."""
    port = _port(port)
    try:
        proj = project.load()
    except project.ProjectError:
        proj = None
    rules = list(faults) if faults is not None else (proj.faults if proj else [])
    bodies = bool(proj and proj.proxy_bodies) if bodies is None else bodies
    for rule in rules:
        faultlib.parse(rule)
    if px.running(port):
        raise RuntimeErrorWithHint(f"a proxy is already running in front of port {port}", "Stop it first: stop_proxy()")
    listen = px.default_listen(port) if listen is None else listen
    return px.start_detached(port, listen, rules, tls=tls, bodies=bodies)


def stop_proxy(port: int | None = None) -> bool:
    """Stop the background proxy. False if none was running."""
    return px.stop(_port(port))


def _rules(method: str, port: int | None, rules: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    for rule in rules:
        faultlib.parse(rule)
    state = px.need_running(_port(port))
    return cast(
        list[dict[str, Any]],
        px.admin(state, method, "faults", None if method == "GET" else {"rules": list(rules)})["rules"],
    )


def faults(port: int | None = None) -> list[dict[str, Any]]:
    """The running proxy's fault rules (``spec``, ``hits``, ``active``...)."""
    return _rules("GET", port)


def add_faults(*rules: str, port: int | None = None) -> list[dict[str, Any]]:
    """Add fault rules; returns all of them."""
    return _rules("POST", port, rules)


def set_faults(*rules: str, port: int | None = None) -> list[dict[str, Any]]:
    """Replace every fault rule; returns them."""
    return _rules("PUT", port, rules)


def clear_faults(port: int | None = None) -> None:
    """Remove every fault rule."""
    px.admin(px.need_running(_port(port)), "DELETE", "faults")


def calls(port: int | None = None, *, last: int | None = None) -> list[dict[str, Any]]:
    """The calls the proxy logged (the ``last`` ones, if given); empty if there is no log."""
    return [] if last == 0 else px.read_calls(px.ProxyFiles(_port(port)).calls, last)
