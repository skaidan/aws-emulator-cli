"""``awsemu bundle``: pack a seed, snapshot, settings and proxy log into one file."""

from __future__ import annotations

import json
import tarfile
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import click

from .. import exitcodes
from .. import proxy as px
from .. import seed as seedlib
from .. import seeding
from .. import ui
from ..context import Ctx, handle_errors, pass_ctx
from ..proxy import ProxyFiles, read_calls


def _find_snapshot(base: Path | None, name: str) -> Path:
    folder = seeding.snapshot_folder(base, name)
    if not (folder / "seed.yaml").is_file():
        raise click.BadParameter(f"no snapshot '{name}' in {base or seeding.snapshots_dir()}")
    return folder


def _read_seed(folder: Path) -> dict | None:
    seed_file = folder / "seed.yaml"
    if seed_file.is_file():
        return json.loads(seedlib.dump(seedlib.load_file(str(seed_file)).data))
    return None


def _read_proxy_log(port: int) -> list[dict]:
    pf = ProxyFiles(port)
    if pf.calls.is_file():
        return read_calls(pf.calls)
    return []


@click.group()
def bundle():
    """Pack a seed, snapshot, settings and proxy log into one file."""


@bundle.command(name="pack")
@click.argument("snapshot", required=False)
@click.option(
    "--dir",
    "base",
    type=click.Path(file_okay=False, path_type=Path),
    help="Where snapshots are kept (default: ~/.aws/emulator-cli/snapshots).",
)
@click.option(
    "--calls-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    metavar="FILE",
    help="A calls log to include (default: the proxy's, for --port).",
)
@click.option(
    "--port",
    type=int,
    help="Port of the emulator whose proxy wrote the calls log (default: awsemu.toml, else 9297).",
)
@click.option("-o", "--output", type=click.Path(dir_okay=False, path_type=Path), help="Write the bundle to this file.")
@click.pass_context
@handle_errors
def bundle_pack(
    ctx: Ctx,
    snapshot: str | None,
    base: Path | None,
    calls_file: Path | None,
    port: int | None,
    output: Path | None,
):
    """Pack a snapshot, its seed, the proxy's calls log and settings into one bundle file.

    \b
      awsemu bundle pack my-snapshot -o my-snapshot.tar.gz
      awsemu bundle pack --calls-file calls.jsonl -o debug.tar.gz
    """
    bundle_data: dict = {"created_at": datetime.now().isoformat(), "sections": {}}

    # Snapshot + seed
    if snapshot:
        folder = _find_snapshot(base, snapshot)
        seed_data = _read_seed(folder)
        bundle_data["sections"]["snapshot"] = {
            "name": snapshot,
            "seed": seed_data,
            "meta": seeding.snapshot_meta(folder),
        }
        ui.echo(f"Included snapshot '{snapshot}'")

    # Proxy calls
    calls_path = calls_file or ProxyFiles(port).calls
    if calls_path and calls_path.is_file():
        calls = read_calls(calls_path)
        bundle_data["sections"]["proxy_calls"] = {
            "file": str(calls_path),
            "call_count": len(calls),
            "calls": calls,
        }
        ui.echo(f"Included {len(calls)} proxy call(s) from {calls_path}")

    # Settings (project)
    try:
        proj = __import__("awsemu.project", fromlist=["load"]).load()
        bundle_data["sections"]["settings"] = {
            "port": proj.port,
            "seed": proj.seed,
            "mode": proj.mode,
            "auth": proj.auth,
            "telemetry": proj.telemetry,
            "idle_timeout": proj.idle_timeout,
            "proxy": proj.proxy,
            "proxy_port": proj.proxy_port,
            "proxy_bodies": proj.proxy_bodies,
            "faults": proj.faults,
        }
    except Exception:
        ui.warn("could not read awsemu.toml settings (no project in this folder)")

    # Write the bundle
    out = output or Path(f"awsemu-bundle-{datetime.now().strftime('%Y%m%d-%H%M%S')}.tar.gz")
    with tarfile.open(out, "w:gz") as tar:
        data = json.dumps(bundle_data, indent=2).encode("utf-8")
        info = tarfile.TarInfo(name="bundle.json")
        info.size = len(data)
        tar.addfile(info, fileobj=__import__("io").BytesIO(data))

    ui.success(f"Wrote bundle {out} ({len(bundle_data['sections'])} section(s))")


@bundle.command(name="open")
@click.argument("bundle_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--dir",
    "out_dir",
    type=click.Path(file_okay=False, path_type=Path),
    help="Extract the bundle into this directory (default: a new folder next to the bundle).",
)
@click.pass_context
@handle_errors
def bundle_open(ctx: Ctx, bundle_file: Path, out_dir: Path | None):
    """Open a bundle file created by ``awsemu bundle pack``.

    Extracts the seed, proxy calls and settings so you can inspect them or
    re-apply the seed with ``awsemu seed apply``.
    """
    out_dir = out_dir or bundle_file.with_suffix("")
    out_dir.mkdir(parents=True, exist_ok=True)

    with tarfile.open(bundle_file, "r:gz") as tar:
        tar.extractall(out_dir)

    bundle_path = out_dir / "bundle.json"
    if not bundle_path.is_file():
        raise click.BadParameter(f"{bundle_file} is not a valid awsemu bundle (no bundle.json)")

    bundle_data = json.loads(bundle_path.read_text(encoding="utf-8"))
    ui.success(f"Extracted bundle to {out_dir}")

    sections = bundle_data.get("sections", {})
    if "snapshot" in sections:
        snap = sections["snapshot"]
        seed_data = snap.get("seed")
        if seed_data:
            seed_path = out_dir / "snapshot-seed.yaml"
            seed_path.write_text(seedlib.dump(seed_data), encoding="utf-8")
            ui.echo(f"Seed written to {seed_path} ({len(seed_data.get(sections.get('snapshot', {}).get('seed', {}), {}))} section(s))")

    if "proxy_calls" in sections:
        pc = sections["proxy_calls"]
        ui.echo(f"Proxy calls: {pc.get('call_count', '?')} call(s) from {pc.get('file', '?')}")

    if "settings" in sections:
        ui.echo("Settings (awsemu.toml) included in bundle.json")


import sys  # noqa: E402
