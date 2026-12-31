"""``awsemu tf``: run Terraform against the local emulator.

A drop-in replacement for ``terraform`` that points at the local emulator.
Sets AWS_ENDPOINT_URL, credentials, and region so Terraform talks to the emulator.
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


@click.group(name="tf", invoke_without_command=True, context_settings={"ignore_unknown_options": True})
@click.option("--port", type=int, help="Emulator port (overrides awsemu.toml).")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.option("--detach", is_flag=True, help="Run in background.")
@click.option("--log-file", type=click.Path(dir_okay=False, path_type=Path), help="Write Terraform output to file.")
@click.pass_context
@handle_errors
def tf(ctx: click.Context, c: Ctx, port: int | None, args: tuple[str, ...], detach: bool, log_file: Path | None):
    """Run Terraform against the local emulator.

    This is a drop-in replacement for ``terraform`` that automatically configures
    the AWS provider to talk to the local emulator.

    \b
    Examples:
      awsemu tf init
      awsemu tf plan
      awsemu tf apply -auto-approve
      awsemu tf destroy -auto-approve
      awsemu tf providers
      awsemu tf state list
    """
    proj = project.load()
    effective_port = port or (proj.port if proj else default_port)

    require_healthy(effective_port)

    # Build the terraform command
    terraform_cmd = ["terraform"] + list(args)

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

    # Run terraform
    if detach:
        # Background mode
        proc = subprocess.Popen(terraform_cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Started terraform in background (PID: {proc.pid})")
        return

    # Foreground mode
    if log_file:
        with open(log_file, "w") as f:
            proc = subprocess.Popen(terraform_cmd, env=env, stdout=f, stderr=subprocess.STDOUT)
            proc.wait()
    else:
        proc = subprocess.run(terraform_cmd, env=env)

    sys.exit(proc.returncode)


@tf.command(name="init")
@click.option("--port", type=int, help="Emulator port.")
@click.option("-backend-config", multiple=True, help="Backend configuration.")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
@handle_errors
def tf_init(ctx: click.Context, port: int | None, backend_config: tuple[str, ...], args: tuple[str, ...]):
    """Run 'terraform init' with emulator settings."""
    ctx.invoke(tf, args=("init",) + backend_config + args, port=port)


@tf.command(name="plan")
@click.option("--port", type=int, help="Emulator port.")
@click.option("-out", "out_file", type=click.Path(dir_okay=False, path_type=Path), help="Write plan to file.")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
@handle_errors
def tf_plan(ctx: click.Context, port: int | None, out_file: Path | None, args: tuple[str, ...]):
    """Run 'terraform plan' with emulator settings."""
    args_list = list(args)
    if out_file:
        args_list.extend(["-out", str(out_file)])
    ctx.invoke(tf, args=("plan",) + tuple(args_list), port=port)


@tf.command(name="apply")
@click.option("--port", type=int, help="Emulator port.")
@click.option("-auto-approve", is_flag=True, help="Auto-approve the plan.")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
@handle_errors
def tf_apply(ctx: click.Context, port: int | None, auto_approve: bool, args: tuple[str, ...]):
    """Run 'terraform apply' with emulator settings."""
    args_list = list(args)
    if auto_approve:
        args_list.insert(0, "-auto-approve")
    ctx.invoke(tf, args=("apply",) + tuple(args_list), port=port)


@tf.command(name="destroy")
@click.option("--port", type=int, help="Emulator port.")
@click.option("-auto-approve", is_flag=True, help="Auto-approve the destroy.")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
@handle_errors
def tf_destroy(ctx: click.Context, port: int | None, auto_approve: bool, args: tuple[str, ...]):
    """Run 'terraform destroy' with emulator settings."""
    args_list = list(args)
    if auto_approve:
        args_list.insert(0, "-auto-approve")
    ctx.invoke(tf, args=("destroy",) + tuple(args_list), port=port)


@tf.command(name="output")
@click.option("--port", type=int, help="Emulator port.")
@click.option("-json", is_flag=True, help="Output JSON.")
@click.argument("name", required=False)
@click.pass_context
@handle_errors
def tf_output(ctx: click.Context, port: int | None, json: bool, name: str | None):
    """Show Terraform outputs."""
    args = ["output"]
    if json:
        args.append("-json")
    if name:
        args.append(name)
    ctx.invoke(tf, args=tuple(args), port=port)


@tf.command(name="state")
@click.argument("subcommand", type=click.Choice(["list", "show", "rm", "mv"]))
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.option("--port", type=int, help="Emulator port.")
@click.pass_context
@handle_errors
def tf_state(ctx: click.Context, subcommand: str, args: tuple[str, ...], port: int | None):
    """Run 'terraform state' subcommands."""
    ctx.invoke(tf, args=("state", subcommand) + args, port=port)


@tf.command(name="providers")
@click.option("--port", type=int, help="Emulator port.")
@click.option("-json", is_flag=True, help="Output JSON.")
@click.pass_context
@handle_errors
def tf_providers(ctx: click.Context, port: int | None, json: bool):
    """Show Terraform providers."""
    args = ["providers"]
    if json:
        args.append("-json")
    ctx.invoke(tf, args=tuple(args), port=port)


@tf.command(name="version")
@click.option("--port", type=int, help="Emulator port.")
@click.pass_context
@handle_errors
def tf_version(ctx: click.Context, port: int | None):
    """Show Terraform version."""
    ctx.invoke(tf, args=("version",), port=port)


def default_port() -> int:
    """Get default port from project or fallback."""
    proj = project.load()
    return proj.port if proj else 9297