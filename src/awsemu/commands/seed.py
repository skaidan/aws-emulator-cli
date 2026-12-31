"""``awsemu seed``: apply, validate and export seed files (see ``awsemu.seed``)."""

from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

import click

from .. import exitcodes, seeding
from .. import seed as seedlib
from .. import ui
from ..context import Ctx, handle_errors, pass_ctx
from ..runtime import RuntimeErrorWithHint
from ..services import fake_data


RESULT_STYLE = {"created": "ok", "updated": "info", "unchanged": "muted", "failed": "error"}


def load_or_fail(path: str) -> seedlib.Seed:
    try:
        seed = seedlib.load_file(path)
    except seedlib.SeedError as exc:
        for p in exc.problems:
            ui.error(p.format(exc.source))
        raise SystemExit(exitcodes.USAGE) from exc
    for w in seed.warnings:
        ui.warn(w)
    return seed


def run_apply(seed: seedlib.Seed, port: int) -> None:
    """Apply and print the report; exits 1 if anything failed."""
    started = time.monotonic()
    report = seeding.apply(seed, port, say=ui.info)
    rows = [
        [kind, name, ui.styled(result, RESULT_STYLE.get(result)), detail] for kind, name, result, detail in report.rows
    ]
    ui.table(["kind", "name", "result", "detail"], rows, title=f"seed {seed.source}")
    counts: dict[str, int] = {}
    for row in report.rows:
        key = str(row[2])
        counts[key] = counts.get(key, 0) + 1
    summary = ", ".join(f"{n} {k}" for k, n in counts.items())
    if report.failures:
        ui.error(f"seed applied with errors ({summary})")
        raise SystemExit(exitcodes.FAILED)
    ui.success(f"seed applied in {time.monotonic() - started:.1f}s ({summary})")


# =========================================================================== commands


@click.group()
def seed():
    """Seed files: the same starting data after every start or reset."""


@seed.command(name="apply")
@click.argument("file", type=click.Path(dir_okay=False))
@pass_ctx
@handle_errors
def apply_cmd(c: Ctx, file: str):
    """Create what FILE describes. Safe to run again: existing things are updated or left alone.

    \b
      awsemu seed apply seed.yaml
      awsemu start --seed seed.yaml     # start and apply in one step
      awsemu reset --seed seed.yaml     # empty state + seed
    """
    run_apply(load_or_fail(file), c.port)


@seed.command(name="validate")
@click.argument("file", type=click.Path(dir_okay=False))
def validate_cmd(file: str):
    """Check FILE without touching the emulator (errors show line and field)."""
    s = load_or_fail(file)
    counts = ", ".join(f"{n} {k}" for k, n in s.count().items()) or "nothing"
    ui.success(f"{file} is valid: {counts}")


@seed.command(name="export")
@click.option(
    "-o", "--output", type=click.Path(dir_okay=False, path_type=Path), help="Write to this file (default: stdout)."
)
@click.option(
    "--objects-dir",
    type=click.Path(file_okay=False, path_type=Path),
    help="Save binary or large S3 objects, and Lambda functions' code, here (referenced from the seed).",
)
@click.option("--no-secrets", is_flag=True, help="Leave out secrets and SecureString parameters.")
@click.option(
    "-s",
    "--section",
    "sections",
    multiple=True,
    type=click.Choice(seedlib.SECTIONS),
    help="Only these sections. Repeatable.",
)
@pass_ctx
@handle_errors
def export_cmd(c: Ctx, output: Path | None, objects_dir: Path | None, no_secrets: bool, sections):
    """Write what's in the emulator now as a seed file.

    Secret values and SecureString parameters are exported in plain text
    unless --no-secrets.
    """
    out_dir = (output.parent if output else Path(".")).resolve()
    data, notes = seeding.export(
        c.port,
        set(sections) or set(seedlib.SECTIONS),
        objects_dir.resolve() if objects_dir else None,
        out_dir,
        not no_secrets,
    )
    header = (
        f"# Seed exported by awsemu from port {c.port} on "
        f"{datetime.now().strftime('%Y-%m-%d %H:%M')}.\n"
        "# Apply it with: awsemu seed apply <this file>\n"
    )
    text = header + seedlib.dump(data)
    for n in notes:
        ui.warn(n)
    if output:
        output.write_text(text, encoding="utf-8")
        counts = ", ".join(f"{len(v)} {k}" for k, v in data.items() if isinstance(v, list)) or "nothing"
        ui.success(f"wrote {output} ({counts})")
        if not no_secrets and (
            data.get("secrets") or any(p.get("type") == "SecureString" for p in data.get("parameters", []))
        ):
            ui.warn(f"{output} contains secret values in plain text")
    else:
        click.echo(text, nl=False)


@seed.command(name="import")
@click.option(
    "--profile",
    required=True,
    metavar="NAME",
    help="The AWS profile to read with (required: the default credentials are never used).",
)
@click.option("--region", metavar="REGION", help="Region to read (default: the profile's).")
@click.option(
    "-o", "--output", type=click.Path(dir_okay=False, path_type=Path), help="Write to this file (default: stdout)."
)
@click.option(
    "-s",
    "--section",
    "sections",
    multiple=True,
    type=click.Choice(seedlib.SECTIONS),
    help="Only these sections. Repeatable.",
)
@click.option("--yes", is_flag=True, help="Don't ask before reading the account.")
@handle_errors
def import_cmd(profile: str, region, output: Path | None, sections, yes: bool):
    """Write a seed from a real AWS account's configuration, read-only.

    \\b
      awsemu seed import --profile dev --region eu-west-1 -o seed.yaml
      awsemu seed apply seed.yaml

    Reads buckets (not their objects), queues, tables (not their items),
    topics, parameters (SecureString values replaced), secrets (names only),
    streams, state machines and rules. Any call that isn't a read is refused
    before it's sent, and AWS_ENDPOINT_URL is ignored. Guide: docs/seeds.md.
    """
    from .. import realaccount as ra

    try:
        sess = ra.session(profile, region)
        if not sess.region_name:
            raise click.UsageError(f"profile '{profile}' has no Region: pass --region")
        who = ra.client(sess, "sts").get_caller_identity()
    except ra.NotReadOnly as exc:
        raise RuntimeErrorWithHint(str(exc)) from exc
    except Exception as exc:
        if type(exc).__name__ in ("ProfileNotFound", "NoCredentialsError", "PartialCredentialsError"):
            raise RuntimeErrorWithHint(
                f"can't use profile '{profile}': {exc}", "List your profiles with: aws configure list-profiles"
            ) from exc
        raise
    ui.echo(
        f"Reading AWS account {who['Account']} ({who['Arn']}), Region {sess.region_name}, read-only.", "warn", err=True
    )
    if not yes:
        if not sys.stdin.isatty():
            raise click.UsageError("reading a real account needs --yes when there's no terminal to ask")
        click.confirm("Go on?", abort=True, err=True)
    try:
        data, notes = ra.import_seed(sess, set(sections) or set(seedlib.SECTIONS))
    except ra.NotReadOnly as exc:  # pragma: no cover - a bug if it happens: say so loudly
        raise RuntimeErrorWithHint(str(exc)) from exc
    header = (
        f"# Seed imported by awsemu from AWS account {who['Account']}, {sess.region_name}, on "
        f"{datetime.now().strftime('%Y-%m-%d %H:%M')} (configuration only, read-only).\n"
        "# Secret values are placeholders. Apply it with: awsemu seed apply <this file>\n"
    )
    text = header + seedlib.dump(data)
    for n in notes:
        ui.warn(n)
    if output:
        output.write_text(text, encoding="utf-8")
        counts = ", ".join(f"{len(v)} {k}" for k, v in data.items() if isinstance(v, list)) or "nothing"
        ui.success(f"wrote {output} ({counts})")
    else:
        click.echo(text, nl=False)


@seed.command(name="generate")
@click.argument("table")
@click.option("--rows", "rows", type=int, default=10, show_default=True, help="Number of rows to generate.")
@click.option(
    "--from-schema", "schema_file", type=click.Path(exists=True, dir_okay=False), required=True,
    help="JSON schema file mapping field names to types.",
)
@click.option("--pk", "pk", help="Partition key name for the table seed section (required for tables).")
@click.option(
    "--section", "section_type",
    type=click.Choice(["tables", "buckets", "queues"]),
    default="tables", show_default=True,
    help="Seed section type to generate.",
)
@click.option(
    "-o", "--output", type=click.Path(dir_okay=False, path_type=Path),
    help="Write the seed section to this file (default: stdout).",
)
@click.option("--apply", is_flag=True, help="Apply the generated seed to the emulator right away.")
@click.option("--port", type=int, help="Emulator port (for --apply).")
@handle_errors
def generate_cmd(
    table: str,
    rows: int,
    schema_file: str,
    pk: str | None,
    section_type: str,
    output: Path | None,
    apply: bool,
    port: int | None,
):
    """Generate realistic fake data for a table, bucket or queue.

    TABLE is the name of the resource (table, bucket or queue).

    Reads a schema from --from-schema (JSON: {"field": "type", ...}) and
    generates --rows rows of fake data. Supported types: string, text, email,
    url, phone, integer, decimal, boolean, datetime, uuid, json, list, map,
    address.

    \b
      awsemu seed generate users --rows 100 --from-schema schema.json --pk id
      awsemu seed generate products --rows 50 --from-schema schema.json --apply
      awsemu seed generate orders --rows 200 --from-schema schema.json --section queues --output orders.yaml
    """
    schema = fake_data.load_schema(Path(schema_file))
    rows_data = fake_data.generate_rows(schema, rows)
    section = fake_data.generate_seed_section(section_type, table, rows_data, pk)
    text = seedlib.dump({section_type: [section]})

    if output:
        output.write_text(text, encoding="utf-8")
        ui.success(f"wrote {output} ({rows} {section_type[:-1]}(s))")
    else:
        click.echo(text, nl=False)

    if apply:
        from ..seeding import apply as seed_apply
        from ..seed import Seed

        p = port or 9297
        seed = Seed({section_type: [section]}, Path("."))
        report = seed_apply(seed, p, say=ui.info)
        if report.failures:
            ui.error(f"seed applied with {report.failures} failure(s)")
            raise SystemExit(exitcodes.FAILED)
        ui.success(f"applied {rows} {section_type[:-1]}(s) to the emulator on port {p}")


# =========================================================================== from-terraform / from-cdk / from-sam


@seed.command(name="from-terraform")
@click.argument("path", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "-o", "--output", type=click.Path(dir_okay=False, path_type=Path), help="Write seed to this file (default: stdout)."
)
@click.option("--module", multiple=True, help="Only include resources from this module path.")
@click.option("--exclude", multiple=True, help="Exclude resources matching this type pattern.")
@click.option("--yes", is_flag=True, help="Don't ask for confirmation.")
@handle_errors
def from_terraform_cmd(path: Path, output: Path | None, module: tuple[str, ...], exclude: tuple[str, ...], yes: bool):
    """Generate a seed from a Terraform directory.

    Parses .tf files and .tfstate to extract resources supported by the emulator
    and writes a seed file. Reads both configuration and state for complete info.

    \b
      awsemu seed from-terraform ./infra -o seed.yaml
      awsemu seed from-terraform ./infra --module vpc --module rds
    """
    from ..iac import terraform
    import sys

    if not yes:
        click.confirm(f"Parse Terraform from {path}?", abort=True)

    resources = terraform.parse_directory(path, modules=list(module) if module else None)
    excluded = set(exclude) if exclude else set()
    filtered = {k: v for k, v in resources.items() if k not in excluded}

    text = seedlib.dump(filtered)
    header = (
        f"# Seed generated from Terraform: {path}\n"
        f"# Generated on {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        "# Apply with: awsemu seed apply <this file>\n"
    )
    text = header + text

    if output:
        output.write_text(text, encoding="utf-8")
        ui.success(f"wrote {output}")
    else:
        click.echo(text, nl=False)


@seed.command(name="from-cdk")
@click.argument("path", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "-o", "--output", type=click.Path(dir_okay=False, path_type=Path), help="Write seed to this file (default: stdout)."
)
@click.option("--app", help="CDK app command (e.g., 'cdk.out' directory or 'cdk synth' command).")
@click.option("--stack", multiple=True, help="Only include resources from this stack.")
@click.option("--exclude", multiple=True, help="Exclude resources matching this type pattern.")
@click.option("--yes", is_flag=True, help="Don't ask for confirmation.")
@handle_errors
def from_cdk_cmd(path: Path, output: Path | None, app: str | None, stack: tuple[str, ...], exclude: tuple[str, ...], yes: bool):
    """Generate a seed from a CDK project.

    Parses cdk.out or runs 'cdk synth' to extract resources supported by the emulator
    and writes a seed file.

    \b
      awsemu seed from-cdk ./infra --app "cdk synth" -o seed.yaml
      awsemu seed from-cdk ./infra --stack MyStack --stack OtherStack
    """
    from ..iac import cdk
    import sys

    if not yes:
        click.confirm(f"Parse CDK from {path}?", abort=True)

    cdk_path = path / "cdk.out" if (path / "cdk.out").exists() else None
    resources = cdk.parse(path, app_command=app, stacks=list(stack) if stack else None, cdk_out=cdk_path)
    excluded = set(exclude) if exclude else set()
    filtered = {k: v for k, v in resources.items() if k not in excluded}

    text = seedlib.dump(filtered)
    header = (
        f"# Seed generated from CDK: {path}\n"
        f"# Generated on {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        "# Apply with: awsemu seed apply <this file>\n"
    )
    text = header + text

    if output:
        output.write_text(text, encoding="utf-8")
        ui.success(f"wrote {output}")
    else:
        click.echo(text, nl=False)


@seed.command(name="from-sam")
@click.argument("path", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "-o", "--output", type=click.Path(dir_okay=False, path_type=Path), help="Write seed to this file (default: stdout)."
)
@click.option("--template", help="SAM template file (default: template.yaml).")
@click.option("--parameter", multiple=True, help="Parameter overrides as KEY=VALUE.")
@click.option("--exclude", multiple=True, help="Exclude resources matching this type pattern.")
@click.option("--yes", is_flag=True, help="Don't ask for confirmation.")
@handle_errors
def from_sam_cmd(path: Path, output: Path | None, template: str | None, parameter: tuple[str, ...], exclude: tuple[str, ...], yes: bool):
    """Generate a seed from a SAM project.

    Parses SAM template.yaml to extract resources supported by the emulator
    and writes a seed file.

    \b
      awsemu seed from-sam ./infra -o seed.yaml
      awsemu seed from-sam ./infra --template template.yaml --parameter Env=dev
    """
    from ..iac import sam
    import sys

    if not yes:
        click.confirm(f"Parse SAM from {path}?", abort=True)

    resources = sam.parse(path, template_file=template, parameters=dict(p.split("=", 1) for p in parameter))
    excluded = set(exclude) if exclude else set()
    filtered = {k: v for k, v in resources.items() if k not in excluded}

    text = seedlib.dump(filtered)
    header = (
        f"# Seed generated from SAM: {path}\n"
        f"# Generated on {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        "# Apply with: awsemu seed apply <this file>\n"
    )
    text = header + text

    if output:
        output.write_text(text, encoding="utf-8")
        ui.success(f"wrote {output}")
    else:
        click.echo(text, nl=False)

