"""``awsemu shims``: drop-in replacements for awslocal, tflocal, cdklocal (v0.21).

These wrappers point the AWS CLI, Terraform and CDK at the local emulator so
someone coming from LocalStack doesn't have to rewrite their scripts.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import click

from .. import ui
from ..context import Ctx, handle_errors, pass_ctx
from ..project import default_port


def _shim_body(name: str, port: int) -> str:
    """The body of a shim script: set endpoint env and exec the real tool."""
    return f"""#!/usr/bin/env python3
import os, sys
os.environ["AWS_ENDPOINT_URL"] = "http://127.0.0.1:{port}"
os.environ["AWS_ACCESS_KEY_ID"] = os.environ.get("AWS_ACCESS_KEY_ID", "test")
os.environ["AWS_SECRET_ACCESS_KEY"] = os.environ.get("AWS_SECRET_ACCESS_KEY", "test")
os.environ["AWS_DEFAULT_REGION"] = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
if __name__ == "__main__":
    sys.exit(subprocess.call(["{name}"] + sys.argv[1:]))
"""


@click.group()
def shims():
    """Install drop-in replacements for awslocal, tflocal, cdklocal."""


@shims.command(name="install")
@click.option(
    "--dir",
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory to install shims into (default: first dir on PATH that is writable).",
)
@click.option(
    "--port",
    type=int,
    default=default_port,
    show_default=True,
    help="Emulator port the shims point at.",
)
@click.option("--force", is_flag=True, help="Overwrite existing shims.")
@pass_ctx
@handle_errors
def shims_install(c: Ctx, base: Path | None, port: int, force: bool):
    """Install awslocal, tflocal and cdklocal shims.

    Each shim sets AWS_ENDPOINT_URL=http://127.0.0.1:<port> and execs the real
    aws/terraform/cdk, so your existing scripts keep working against the emulator.

    \b
      awsemu shims install                 # install into PATH
      awsemu shims install --dir ./bin     # install into ./bin
      awsemu shims install --port 9400     # point at a different port
    """
    target_dir = base
    if target_dir is None:
        # Find the first dir on PATH that exists and is writable.
        for part in os.environ.get("PATH", "").split(os.pathsep):
            p = Path(part)
            if p.is_dir() and os.access(p, os.W_OK):
                target_dir = p
                break
        if target_dir is None:
            raise RuntimeError(
                "no writable directory on PATH",
                "Use --dir DIR to choose where to install the shims.",
            )

    target_dir.mkdir(parents=True, exist_ok=True)

    for name in ("awslocal", "tflocal", "cdklocal"):
        dest = target_dir / name
        if dest.exists() and not force:
            raise click.BadParameter(f"{dest} already exists", param_hint="--force")
        body = _shim_body(name, port)
        dest.write_text(body, encoding="utf-8")
        dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        ui.success(f"installed {dest}")
    ui.echo(
        f"Shims installed in {target_dir}. Make sure {target_dir} is on your PATH, "
        "then run: awslocal s3 ls",
        "muted",
    )
