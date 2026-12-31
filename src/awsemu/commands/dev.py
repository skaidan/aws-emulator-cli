"""``awsemu dev``: the local development loop (v0.19).

Starts the emulator, applies the seed, starts the proxy, and watches for
changes — all in one command. Ctrl+C stops everything.
"""

from __future__ import annotations

import signal
import subprocess
import sys
import time
import threading
from pathlib import Path
from typing import Callable

import click

from .. import project, ui
from ..context import Ctx, handle_errors, pass_ctx


class FileWatcher:
    """Watches files and directories for changes, triggering callbacks on modification."""

    def __init__(self, poll_interval: float = 1.0):
        self.poll_interval = poll_interval
        self._watched: dict[Path, tuple[float, Callable[[], None]]] = {}
        self._running = False
        self._thread: threading.Thread | None = None

    def watch(self, path: Path, callback: Callable[[], None]) -> None:
        """Add a file or directory to watch. Callback is called on any modification."""
        path = Path(path).resolve()
        if path.exists():
            mtime = path.stat().st_mtime
        else:
            mtime = 0.0
        self._watched[path] = (mtime, callback)

    def unwatch(self, path: Path) -> None:
        """Stop watching a path."""
        self._watched.pop(path.resolve(), None)

    def start(self) -> None:
        """Start the background polling thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the background polling thread."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _poll_loop(self) -> None:
        while self._running:
            for path, (last_mtime, callback) in list(self._watched.items()):
                try:
                    if path.is_file():
                        current_mtime = path.stat().st_mtime
                    elif path.is_dir():
                        # For directories, check the newest file
                        current_mtime = max(
                            (f.stat().st_mtime for f in path.rglob("*") if f.is_file()),
                            default=0.0
                        )
                    else:
                        continue

                    if current_mtime > last_mtime:
                        self._watched[path] = (current_mtime, callback)
                        try:
                            callback()
                        except Exception:
                            # Don't let callback errors crash the watcher
                            pass
                except (OSError, FileNotFoundError):
                    # File might have been deleted
                    pass
            time.sleep(self.poll_interval)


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
        raise SystemExit(1)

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

    procs = [p for p in (proc, proxy_proc) if p is not None]

    # --- File watcher setup ---
    watcher = FileWatcher(poll_interval=1.0)

    def add_lambda_watchers():
        """Add watchers for Lambda source folders from the seed."""
        if not effective_seed:
            return
        try:
            import yaml
            seed_data = yaml.safe_load(Path(effective_seed).read_text(encoding="utf-8"))
            for entry in seed_data.get("functions", []):
                code_path = entry.get("code")
                if code_path and not code_path.startswith(("s3://", "http://", "https://")):
                    path = Path(code_path).resolve()
                    if path.exists():
                        watcher.watch(path, lambda e=entry: redeploy_function(e, effective_port))
        except Exception:
            pass

    def add_statemachine_watchers():
        """Add watchers for Step Functions definition files from the seed."""
        if not effective_seed:
            return
        try:
            import yaml
            seed_data = yaml.safe_load(Path(effective_seed).read_text(encoding="utf-8"))
            for entry in seed_data.get("state_machines", []):
                def_path = entry.get("definition")
                if def_path and isinstance(def_path, str) and not def_path.startswith(("s3://", "http://", "https://")):
                    path = Path(def_path).resolve()
                    if path.exists():
                        watcher.watch(path, lambda e=entry: redeploy_statemachine(e, effective_port))
        except Exception:
            pass

    def add_openapi_watchers():
        """Add watchers for OpenAPI spec files from the seed."""
        if not effective_seed:
            return
        try:
            import yaml
            seed_data = yaml.safe_load(Path(effective_seed).read_text(encoding="utf-8"))
            for entry in seed_data.get("apis", []):
                openapi_path = entry.get("openapi")
                if openapi_path and isinstance(openapi_path, str) and not openapi_path.startswith(("s3://", "http://", "https://")):
                    path = Path(openapi_path).resolve()
                    if path.exists():
                        watcher.watch(path, lambda e=entry: redeploy_api(e, effective_port))
        except Exception:
            pass

    def redeploy_function(entry: dict, port: int) -> None:
        """Redeploy a Lambda function on change."""
        ui.echo(f"Lambda code changed, redeploying {entry.get('name', 'function')}...", style="info")
        try:
            deploy_cmd = [
                sys.executable, "-m", "awsemu.cli",
                "--port", str(port),
                "lambda", "deploy", entry.get("name", "")
            ]
            if entry.get("code"):
                deploy_cmd.extend([entry["code"]])
            if entry.get("handler"):
                deploy_cmd.extend(["--handler", entry["handler"]])
            if entry.get("runtime"):
                deploy_cmd.extend(["--runtime", entry["runtime"]])
            subprocess.run(deploy_cmd, check=True, capture_output=True, text=True, timeout=60)
            ui.success(f"Redeployed {entry.get('name', 'function')}")
        except subprocess.CalledProcessError as e:
            ui.error(f"Failed to redeploy: {e.stderr}")
        except Exception as e:
            ui.error(f"Error redeploying: {e}")

    def redeploy_statemachine(entry: dict, port: int) -> None:
        """Redeploy a Step Functions state machine on change."""
        ui.echo(f"State machine definition changed, redeploying {entry.get('name', 'state machine')}...", style="info")
        try:
            deploy_cmd = [
                sys.executable, "-m", "awsemu.cli",
                "--port", str(port),
                "sfn", "deploy", entry.get("name", "")
            ]
            if entry.get("definition"):
                deploy_cmd.extend([entry["definition"]])
            subprocess.run(deploy_cmd, check=True, capture_output=True, text=True, timeout=60)
            ui.success(f"Redeployed {entry.get('name', 'state machine')}")
        except subprocess.CalledProcessError as e:
            ui.error(f"Failed to redeploy: {e.stderr}")
        except Exception as e:
            ui.error(f"Error redeploying: {e}")

    def redeploy_api(entry: dict, port: int) -> None:
        """Redeploy an API Gateway on OpenAPI spec change."""
        ui.echo(f"OpenAPI spec changed, redeploying API {entry.get('name', 'API')}...", style="info")
        try:
            deploy_cmd = [
                sys.executable, "-m", "awsemu.cli",
                "--port", str(port),
                "api", "deploy", entry.get("name", "")
            ]
            if entry.get("openapi"):
                deploy_cmd.extend(["--openapi", entry["openapi"]])
            subprocess.run(deploy_cmd, check=True, capture_output=True, text=True, timeout=60)
            ui.success(f"Redeployed API {entry.get('name', 'API')}")
        except subprocess.CalledProcessError as e:
            ui.error(f"Failed to redeploy: {e.stderr}")
        except Exception as e:
            ui.error(f"Error redeploying: {e}")

    # --- File watcher setup ---
    watcher = FileWatcher(poll_interval=1.0)

    def add_lambda_watchers():
        """Add watchers for Lambda source folders from the seed."""
        if not effective_seed:
            return
        try:
            import yaml
            seed_data = yaml.safe_load(Path(effective_seed).read_text(encoding="utf-8"))
            for entry in seed_data.get("functions", []):
                code_path = entry.get("code")
                if code_path and not code_path.startswith(("s3://", "http://", "https://")):
                    path = Path(code_path).resolve()
                    if path.exists():
                        watcher.watch(path, lambda e=entry: redeploy_function(e, effective_port))
        except Exception:
            pass

    def add_statemachine_watchers():
        """Add watchers for Step Functions definition files from the seed."""
        if not effective_seed:
            return
        try:
            import yaml
            seed_data = yaml.safe_load(Path(effective_seed).read_text(encoding="utf-8"))
            for entry in seed_data.get("state_machines", []):
                def_path = entry.get("definition")
                if def_path and isinstance(def_path, str) and not def_path.startswith(("s3://", "http://", "https://")):
                    path = Path(def_path).resolve()
                    if path.exists():
                        watcher.watch(path, lambda e=entry: redeploy_statemachine(e, effective_port))
        except Exception:
            pass

    def add_openapi_watchers():
        """Add watchers for OpenAPI spec files from the seed."""
        if not effective_seed:
            return
        try:
            import yaml
            seed_data = yaml.safe_load(Path(effective_seed).read_text(encoding="utf-8"))
            for entry in seed_data.get("apis", []):
                openapi_path = entry.get("openapi")
                if openapi_path and isinstance(openapi_path, str) and not openapi_path.startswith(("s3://", "http://", "https://")):
                    path = Path(openapi_path).resolve()
                    if path.exists():
                        watcher.watch(path, lambda e=entry: redeploy_api(e, effective_port))
        except Exception:
            pass

    def redeploy_function(entry: dict, port: int) -> None:
        """Redeploy a Lambda function on change."""
        ui.echo(f"Lambda code changed, redeploying {entry.get('name', 'function')}...", style="info")
        try:
            deploy_cmd = [
                sys.executable, "-m", "awsemu.cli",
                "--port", str(port),
                "lambda", "deploy", entry.get("name", "")
            ]
            if entry.get("code"):
                deploy_cmd.extend([entry["code"]])
            if entry.get("handler"):
                deploy_cmd.extend(["--handler", entry["handler"]])
            if entry.get("runtime"):
                deploy_cmd.extend(["--runtime", entry["runtime"]])
            subprocess.run(deploy_cmd, check=True, capture_output=True, text=True, timeout=60)
            ui.success(f"Redeployed {entry.get('name', 'function')}")
        except subprocess.CalledProcessError as e:
            ui.error(f"Failed to redeploy: {e.stderr}")
        except Exception as e:
            ui.error(f"Error redeploying: {e}")

    def redeploy_statemachine(entry: dict, port: int) -> None:
        """Redeploy a Step Functions state machine on change."""
        ui.echo(f"State machine definition changed, redeploying {entry.get('name', 'state machine')}...", style="info")
        try:
            deploy_cmd = [
                sys.executable, "-m", "awsemu.cli",
                "--port", str(port),
                "sfn", "deploy", entry.get("name", "")
            ]
            if entry.get("definition"):
                deploy_cmd.extend([entry["definition"]])
            subprocess.run(deploy_cmd, check=True, capture_output=True, text=True, timeout=60)
            ui.success(f"Redeployed {entry.get('name', 'state machine')}")
        except subprocess.CalledProcessError as e:
            ui.error(f"Failed to redeploy: {e.stderr}")
        except Exception as e:
            ui.error(f"Error redeploying: {e}")

    def redeploy_api(entry: dict, port: int) -> None:
        """Redeploy an API Gateway on OpenAPI spec change."""
        ui.echo(f"OpenAPI spec changed, redeploying API {entry.get('name', 'API')}...", style="info")
        try:
            deploy_cmd = [
                sys.executable, "-m", "awsemu.cli",
                "--port", str(port),
                "api", "deploy", entry.get("name", "")
            ]
            if entry.get("openapi"):
                deploy_cmd.extend(["--openapi", entry["openapi"]])
            subprocess.run(deploy_cmd, check=True, capture_output=True, text=True, timeout=60)
            ui.success(f"Redeployed API {entry.get('name', 'API')}")
        except subprocess.CalledProcessError as e:
            ui.error(f"Failed to redeploy: {e.stderr}")
        except Exception as e:
            ui.error(f"Error redeploying: {e}")

    def redeploy_rules(port: int) -> None:
        """Redeploy EventBridge rules on seed file change."""
        ui.echo("Seed file changed, redeploying EventBridge rules...", style="info")
        try:
            deploy_cmd = [
                sys.executable, "-m", "awsemu.cli",
                "--port", str(port),
                "seed", "apply", "--section", "rules"
            ]
            subprocess.run(deploy_cmd, check=True, capture_output=True, text=True, timeout=60)
            ui.success("Redeployed EventBridge rules")
        except subprocess.CalledProcessError as e:
            ui.error(f"Failed to redeploy rules: {e.stderr}")
        except Exception as e:
            ui.error(f"Error redeploying rules: {e}")

    ui.echo("Development loop running. Press Ctrl+C to stop everything.", style="info")

    procs = [p for p in (proc, proxy_proc) if p is not None]

    def cleanup(signum=None, frame=None):
        watcher.stop()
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