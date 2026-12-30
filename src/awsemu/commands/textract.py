"""``awsemu textract``: Textract document analysis (v0.16)."""

from __future__ import annotations

import click

from .. import ui
from ..clients import client
from ..context import Ctx, handle_errors, pass_ctx
from ..services import textract as svc


@click.group()
def textract():
    """Textract: document text analysis."""


@textract.command(name="ls")
@pass_ctx
@handle_errors
def ls(c: Ctx):
    """Textract has no listable control-plane resources.

    Use ``awsemu call textract <operation>`` to call individual operations
    (AnalyzeDocument, DetectDocumentText, …).
    """
    found = svc.names(client("textract", c.port))
    if not found:
        click.echo("Textract has no listable control-plane resources.")
        return
    ui.table(["Resource"], [[n] for n in found])
