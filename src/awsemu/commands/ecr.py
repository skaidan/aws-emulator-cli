"""``awsemu ecr``: repositories, and logging Docker in to the emulator's registry."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import ecr as svc

MAX_TAGS = 5  # tags shown per repository in the table


@click.group()
def ecr():
    """ECR: repositories and their images, and Docker credentials for the local registry."""


@ecr.command(name="ls")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List repositories with their URI, image count and tags."""
    found = svc.repositories(client("ecr", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["repository", "uri", "images", "tags"],
        [
            [r.repository, r.uri, r.images, ", ".join(r.tags[:MAX_TAGS]) + (" ..." if len(r.tags) > MAX_TAGS else "")]
            for r in found
        ],
        empty="No repositories. Add some under 'repositories:' in a seed.",
    )


@ecr.command(name="login")
@click.option(
    "--print",
    "print_",
    is_flag=True,
    help="Print the registry password (like 'aws ecr get-login-password') instead of running docker login.",
)
@pass_ctx
@handle_errors
def login(c: Ctx, print_: bool):
    """Log Docker in to the emulator's registry, so it can pull what you put in a repository.

    The password goes to 'docker login' through stdin. The emulator serves a read-only
    registry: pulls work, pushes ('docker push') are refused. If Docker doesn't trust the emulator's
    certificate, the steps to fix it are printed (127.0.0.1 needs none).
    """
    reg = svc.registry(client("ecr", c.port))
    if print_:
        click.echo(reg.password)  # plain: a rich console would wrap it
        click.echo(
            f"log in with: awsemu ecr login --print | docker login -u {reg.username} --password-stdin {reg.host}",
            err=True,
        )
        return
    svc.login(c.port, reg)
    ui.success(f"Docker is logged in to {reg.host}")
    ui.info(f"Pull with: docker pull {reg.host}/REPOSITORY:TAG")
