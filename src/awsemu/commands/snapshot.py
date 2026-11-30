"""``awsemu snapshot``: save and restore a whole scenario.

The emulator has no snapshots of its own (its state lives in memory), so a snapshot is
a seed: ``seed export`` of everything, with the files it needs, plus a little metadata.
Restoring empties the emulator (a restart) and applies it.

Layout of ``<dir>/<NAME>/``::

    seed.yaml        # what to recreate
    files/           # S3 objects that don't fit in the seed, Lambda code
    snapshot.json    # when, from which port and emulator version, what's inside
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import click

from .. import exitcodes, seeding, ui
from ..context import Ctx, handle_errors, json_option, pass_ctx, yes_option
from ..errors import UsageError
from ..runtime import RuntimeErrorWithHint


def _dir_option(fn):
    return click.option(
        "--dir",
        "base",
        type=click.Path(file_okay=False, path_type=Path),
        metavar="DIR",
        help="Where snapshots are kept (default: ~/.aws/emulator-cli/snapshots).",
    )(fn)


def _folder(base: Path | None, name: str) -> Path:
    try:
        return seeding.snapshot_folder(base, name)
    except UsageError as exc:
        raise click.BadParameter(str(exc), param_hint="'NAME'") from exc


@click.group()
def snapshot():
    """Save and restore a whole scenario (the emulator has no snapshots of its own).

    \b
      awsemu snapshot save checkout-ready     # everything in the emulator now
      awsemu snapshot restore checkout-ready  # empty it and put that back
      awsemu snapshot ls

    A snapshot is a seed (see 'awsemu seed') with the files it needs: S3 objects
    and Lambda code. It may contain secrets in plain text, so the default place
    is your home folder; --no-secrets leaves them out.
    """


@snapshot.command()
@click.argument("name")
@_dir_option
@click.option("--no-secrets", is_flag=True, help="Leave out secrets and SecureString parameters.")
@click.option("--force", is_flag=True, help="Replace a snapshot with the same name.")
@pass_ctx
@handle_errors
def save(c: Ctx, name: str, base: Path | None, no_secrets: bool, force: bool):
    """Save everything in the emulator as snapshot NAME."""
    _folder(base, name)  # a bad name is a usage error, before anything is exported
    saved = seeding.save_snapshot(c.port, name, base, secrets=not no_secrets, force=force)
    notes = seeding.snapshot_meta(Path(saved.path)).get("notes", [])
    counts = saved.counts
    folder = saved.path
    for note in notes:
        ui.warn(note)
    summary = ", ".join(f"{n} {k}" for k, n in counts.items()) or "nothing (the emulator is empty)"
    ui.success(f"Saved snapshot '{name}': {summary}")
    ui.echo(str(folder), "muted")
    if saved.secrets:
        ui.warn("it contains secret values in plain text (--no-secrets leaves them out)")


@snapshot.command()
@click.argument("name")
@_dir_option
@click.option(
    "--no-reset", is_flag=True, help="Apply it on top of what's there instead of emptying the emulator first."
)
@pass_ctx
@click.pass_context
@handle_errors
def restore(ctx, c: Ctx, name: str, base: Path | None, no_reset: bool):
    """Empty the emulator (a restart) and recreate snapshot NAME."""
    from .seed import load_or_fail, run_apply

    folder = _folder(base, name)
    if not (folder / "seed.yaml").is_file():
        raise RuntimeErrorWithHint(f"no snapshot '{name}' in {folder.parent}", "List them with: awsemu snapshot ls")
    meta = seeding.snapshot_meta(folder)
    saved_with, now = meta.get("emulator_version"), seeding.installed_version()
    if saved_with and now and saved_with != now:
        ui.warn(f"saved with emulator {saved_with}, restoring into {now}: behaviour may differ")
    if no_reset:
        run_apply(load_or_fail(str(folder / "seed.yaml")), c.port)
        return
    from .lifecycle import restart

    ctx.invoke(restart, seed_file=str(folder / "seed.yaml"))


@snapshot.command(name="ls")
@_dir_option
@json_option
@handle_errors
def ls(base: Path | None, as_json: bool):
    """List the saved snapshots."""
    root = base or seeding.snapshots_dir()
    snaps = seeding.list_snapshots(root)
    if as_json:
        ui.print_json([x.as_dict() for x in snaps])
        return
    if not snaps:
        ui.echo(f"No snapshots in {root}. Save one with: awsemu snapshot save NAME", "muted")
        return
    ui.table(
        ["name", "saved", "emulator", "contents"],
        [
            [
                x.name,
                (x.created_at or "")[:16].replace("T", " "),
                x.emulator_version or "-",
                ", ".join(f"{n} {k}" for k, n in x.counts.items()) or "empty",
            ]
            for x in snaps
        ],
    )


@snapshot.command(name="rm")
@click.argument("name")
@_dir_option
@yes_option
@handle_errors
def rm(name: str, base: Path | None, yes: bool):
    """Delete snapshot NAME."""
    folder = _folder(base, name)
    if not (folder / "seed.yaml").is_file():
        raise RuntimeErrorWithHint(f"no snapshot '{name}' in {folder.parent}", "List them with: awsemu snapshot ls")
    if not yes and not click.confirm(f"Delete snapshot '{name}'?", default=False):
        sys.exit(exitcodes.FAILED)
    shutil.rmtree(folder)
    ui.success(f"Deleted snapshot '{name}'.")
