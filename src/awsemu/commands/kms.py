"""``awsemu kms``: KMS keys and their aliases."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import kms as svc


@click.group()
def kms():
    """KMS keys: the customer-managed keys and their aliases."""


@kms.command(name="ls")
@json_option
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List customer-managed keys with their aliases (never key material)."""
    found = svc.keys(client("kms", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["aliases", "key id", "spec", "usage", "state", "description"],
        [[", ".join(k.aliases), k.keyId, k.keySpec, k.keyUsage, k.keyState, k.description] for k in found],
        empty="No KMS keys. Add some under 'kms_keys:' in a seed.",
    )
