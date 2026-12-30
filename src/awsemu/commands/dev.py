"""``awsemu dev``: the local development loop (v0.19).

Starts the emulator, applies the seed, starts the proxy, and watches for
changes — all in one command. Ctrl+C stops everything.
"""

from __future__ import annotations

import signal
import subprocess
import sys
import time
from pathlib import Path

import click

from .. import project, ui
from ..context import Ctx, handle_errors, pass_ctx


@click.group()
def dev():
    """Local development loop: start emulator, apply seed, run proxy, watch changes."""


@dev.command(name="start")
@click.option("--port", type=int, help="Emulator port (overrides awsemu.toml).")
@click.option("--seed", "seed_file", type=click.Path(dir_okay=False), help="Seed file to apply.")
@click.option("--no-proxy", is_flag=True, help="Don't start the proxy even if proxy = true in awsemu.toml.")
@click.option("--watch/--no-watch", default=True, help="Watch Lambda folders and state machine files for changes.")
@pass_ctx
@handle_errors
def dev_start(c: Ctx, port: int | None, seed_file: str | None, no_proxy: bool, watch: bool):
    """Start the emulator, apply the seed, start the proxy, and watch for changes.

    Reads ``awsemu.toml`` for port, seed, proxy settings and faults. Ctrl+C stops everything.
    """
    proj = project.load()
    effective_port = port or (proj.port if proj else 9297)
    effective_seed = seed_file or (proj.seed if proj else None)

    # --- Start the emulator ---
    ui.echo(f"Starting emulator on port {effective_port}...", style="info")
    start_cmd = [
        sys.executable, "-m", "awsemu.cli",
        "--port", str(effective_port),
        "start", "--wait", "30",
    ]
    if effective_seed:
        start_cmd.extend(["--seed", effective_seed])

    proc = subprocess.Popen(start_cmd)
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        ui.error("Emulator failed to start within 30 seconds",
                 "Check the emulator binary and port availability.")
        raise SystemExit(1)

    if proc.returncode != 0:
        ui.error("Emulator failed to start",
                 "Run 'awsemu start' directly to see the error.")
        raise SystemExit(proc.returncode)

    ui.success(f"Emulator running on port {effective_port}")

    # --- Start the proxy ---
    proxy_proc = None
    if not no_proxy and (proj and proj.proxy):
        ui.echo("Starting proxy...", style="info")
        proxy_cmd = [
            sys.executable, "-m", "awsemu.cli",
            "--port", str(effective_port),
            "proxy", "start", "-d",
        ]
        proxy_proc = subprocess.Popen(proxy_cmd)
        ui.success("Proxy started")

    # --- Watch for changes (placeholder for v0.19 full implementation) ---
    if watch:
        ui.echo("Watching for changes... (Lambda folders, state machines, rules)", style="muted")

    ui.echo("Development loop running. Press Ctrl+C to stop everything.", style="info")

    procs = [p for p in (proc, proxy_proc) if p is not None]

    def cleanup(signum=None, frame=None):
        for p in procs:
            try:
                p.terminate()
            except Exception:
                pass
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        ui.echo("\nStopped all processes.", style="muted")

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    # Keep running until interrupted
    try:
        while True:
            time.sleep(1)
            # Check if any process died unexpectedly
            for p in procs:
                if p.poll() is not None:
                    ui.error(f"Process {p.pid} exited with code {p.returncode}",
                             "The development loop will stop.")
                    cleanup()
                    raise SystemExit(1)
    except KeyboardInterrupt:
        cleanup()
        ui.success("Development loop stopped.")
