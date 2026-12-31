"""``awsemu cdk``: run CDK against the local emulator.

A drop-in replacement for ``cdk`` that points at the local emulator.
Sets AWS_ENDPOINT_URL, credentials, and region so CDK talks to the emulator.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import click

from .. import project
from ..context import Ctx, handle_errors, pass_ctx
from ..health import require_healthy


@click.group(name="cdk", invoke_without_command=True, context_settings={"ignore_unknown_options": True})
@click.option("--port", type=int, help="Emulator port (overrides awsemu.toml).")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.option("--detach", is_flag=True, help="Run in background.")
@click.option("--log-file", type=click.Path(dir_okay=False, path_type=Path), help="Write CDK output to file.")
@click.pass_context
@handle_errors
def cdk(ctx: click.Context, c: Ctx, port: int | None, args: tuple[str, ...], detach: bool, log_file: Path | None):
    """Run CDK against the local emulator.

    This is a drop-in replacement for ``cdk`` that automatically configures
    the AWS SDK to talk to the local emulator.

    \b
    Examples:
      awsemu cdk synth
      awsemu cdk deploy
      awsemu cdk destroy
      awsemu cdk diff
      awsemu cdk list
      awsemu cdk bootstrap
    """
    proj = project.load()
    effective_port = port or (proj.port if proj else default_port)

    require_healthy(effective_port)

    # Build the cdk command
    cdk_cmd = ["cdk"] + list(args)

    # Set up environment
    env = os.environ.copy()
    env.update({
        "AWS_ENDPOINT_URL": f"http://127.0.0.1:{effective_port}",
        "AWS_ACCESS_KEY_ID": os.environ.get("AWS_ACCESS_KEY_ID", "test"),
        "AWS_SECRET_ACCESS_KEY": os.environ.get("AWS_SECRET_ACCESS_KEY", "test"),
        "AWS_DEFAULT_REGION": os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
        # Disable TLS verification for local emulator
        "AWS_CA_BUNDLE": "",
        "AWS_USE_FIPS_ENDPOINT": "false",
    })

    # Run cdk
    if detach:
        # Background mode
        proc = subprocess.Popen(cdk_cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Started cdk in background (PID: {proc.pid})")
        return

    # Foreground mode
    if log_file:
        with open(log_file, "w") as f:
            proc = subprocess.Popen(cdk_cmd, env=env, stdout=f, stderr=subprocess.STDOUT)
            proc.wait()
    else:
        proc = subprocess.run(cdk_cmd, env=env)

    sys.exit(proc.returncode)


@cdk.command(name="synth")
@click.option("--port", type=int, help="Emulator port.")
@click.option("--output", "-o", type=click.Path(dir_okay=False, path_type=Path), help="Output directory.")
@click.option("--no-staging", is_flag=True, help="Skip asset staging.")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
@handle_errors
def cdk_synth(ctx: click.Context, port: int | None, output: Path | None, args: tuple[str, ...]):
    """Run 'cdk synth' with emulator settings."""
    args_list = ["synth"]
    if output:
        args_list.extend(["-o", str(output)])
    args_list.extend(args)
    ctx.invoke(cdk, args=tuple(args_list), port=port)


@cdk.command(name="deploy")
@click.option("--port", type=int, help="Emulator port.")
@click.option("--all", "deploy_all", is_flag=True, help="Deploy all stacks.")
@click.option("--exclusively", is_flag=True, help="Only deploy the specified stacks.")
@click.option("--require-approval", type=click.Choice(["never", "any-change", "broadening"]), default="any-change", help="Require approval.")
@click.option("--force", is_flag=True, help="Force deployment even if no changes.")
@click.argument("stacks", nargs=-1)
@click.pass_context
@handle_errors
def cdk_deploy(ctx: click.Context, port: int | None, deploy_all: bool, exclusively: bool, require_approval: str, force: bool, stacks: tuple[str, ...]):
    """Run 'cdk deploy' with emulator settings."""
    args_list = ["deploy"]
    if deploy_all:
        args_list.append("--all")
    if exclusively:
        args_list.append("--exclusively")
    args_list.extend(["--require-approval", require_approval])
    if force:
        args_list.append("--force")
    args_list.extend(stacks)
    ctx.invoke(cdk, args=tuple(args_list), port=port)


@cdk.command(name="destroy")
@click.option("--port", type=int, help="Emulator port.")
@click.option("--force", is_flag=True, help="Force destroy without confirmation.")
@click.argument("stacks", nargs=-1)
@click.pass_context
@handle_errors
def cdk_destroy(ctx: click.Context, port: int | None, force: bool, stacks: tuple[str, ...]):
    """Run 'cdk destroy' with emulator settings."""
    args_list = ["destroy"]
    if force:
        args_list.append("--force")
    args_list.extend(stacks)
    ctx.invoke(cdk, args=tuple(args_list), port=port)


@cdk.command(name="diff")
@click.option("--port", type=int, help="Emulator port.")
@click.argument("stacks", nargs=-1)
@click.pass_context
@handle_errors
def cdk_diff(ctx: click.Context, port: int | None, stacks: tuple[str, ...]):
    """Run 'cdk diff' with emulator settings."""
    args_list = ["diff"]
    args_list.extend(stacks)
    ctx.invoke(cdk, args=tuple(args_list), port=port)


@cdk.command(name="list")
@click.option("--port", type=int, help="Emulator port.")
@click.option("--long", is_flag=True, help="Show full ARNs.")
@click.pass_context
@handle_errors
def cdk_list(ctx: click.Context, port: int | None, long: bool):
    """List stacks in the app."""
    args_list = ["list"]
    if long:
        args_list.append("--long")
    ctx.invoke(cdk, args=tuple(args_list), port=port)


@cdk.command(name="bootstrap")
@click.option("--port", type=int, help="Emulator port.")
@click.option("--force", is_flag=True, help="Force bootstrap even if already bootstrapped.")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
@handle_errors
def cdk_bootstrap(ctx: click.Context, port: int | None, force: bool, args: tuple[str, ...]):
    """Run 'cdk bootstrap' with emulator settings."""
    args_list = ["bootstrap"]
    if force:
        args_list.append("--force")
    args_list.extend(args)
    ctx.invoke(cdk, args=tuple(args_list), port=port)


@cdk.command(name="doctor")
@click.option("--port", type=int, help="Emulator port.")
@click.pass_context
@handle_errors
def cdk_doctor(ctx: click.Context, port: int | None):
    """Run 'cdk doctor' with emulator settings."""
    ctx.invoke(cdk, args=("doctor",), port=port)


@cdk.command(name="metadata")
@click.option("--port", type=int, help="Emulator port.")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
@handle_errors
def cdk_metadata(ctx: click.Context, port: int | None, args: tuple[str, ...]):
    """Run 'cdk metadata' with emulator settings."""
    ctx.invoke(cdk, args=("metadata",) + args, port=port)


@cdk.command(name="context")
@click.option("--port", type=int, help="Emulator port.")
@click.option("--clear", is_flag=True, help="Clear context.")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
@handle_errors
def cdk_context(ctx: click.Context, port: int | None, clear: bool, args: tuple[str, ...]):
    """Run 'cdk context' with emulator settings."""
    args_list = ["context"]
    if clear:
        args_list.append("--clear")
    args_list.extend(args)
    ctx.invoke(cdk, args=tuple(args_list), port=port)


@cdk.command(name="docs")
@click.option("--port", type=int, help="Emulator port.")
@click.pass_context
@handle_errors
def cdk_docs(ctx: click.Context, port: int | None):
    """Open CDK documentation."""
    ctx.invoke(cdk, args=("docs",), port=port)


@cdk.command(name="init")
@click.option("--port", type=int, help="Emulator port.")
@click.option("--language", type=click.Choice(["typescript", "javascript", "python", "java", "csharp", "go"]), default="typescript", help="Language for the new project.")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
@handle_errors
def cdk_init(ctx: click.Context, port: int | None, language: str, args: tuple[str, ...]):
    """Run 'cdk init' with emulator settings."""
    args_list = ["init", "--language", language]
    args_list.extend(args)
    ctx.invoke(cdk, args=tuple(args_list), port=port)


def default_port() -> int:
    """Get default port from project or fallback."""
    proj = project.load()
    return proj.port if proj else 9297