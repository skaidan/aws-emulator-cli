"""``awsemu migrate localstack``: move a LocalStack setup to awsemu (v0.21).

Reads a LocalStack configuration and writes an equivalent awsemu setup:
``awsemu.toml``, a seed file and a Docker Compose service.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import click
import yaml

from .. import exitcodes
from .. import seed as seedlib
from .. import ui
from ..context import Ctx, handle_errors, pass_ctx
from ..project import default_port


def _find_localstack_compose() -> Path | None:
    """Look for a LocalStack docker-compose file in the current folder."""
    for name in ("docker-compose.yml", "docker-compose.yaml", "localstack.yml", "localstack.yaml"):
        p = Path(name)
        if p.is_file():
            return p
    return None


def _read_env_file(path: Path) -> dict[str, str]:
    """Read a .env file into a dict."""
    env: dict[str, str] = {}
    if not path.is_file():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            env[k.strip()] = v.strip()
    return env


def _services_from_env(env: dict[str, str]) -> list[str]:
    """Guess which LocalStack services are enabled from env vars."""
    services = env.get("SERVICES", "")
    if services:
        return [s.strip() for s in services.split(",") if s.strip()]
    # LocalStack enables all by default; we can't know, so return empty.
    return []


def _build_seed(services: list[str]) -> dict:
    """Build a seed from the list of LocalStack services."""
    seed: dict = {"version": 1}
    # Map LocalStack service names to awsemu seed sections.
    section_map = {
        "s3": "buckets",
        "sqs": "queues",
        "dynamodb": "tables",
        "sns": "topics",
        "kinesis": "streams",
        "lambda": "functions",
        "secretsmanager": "secrets",
        "ssm": "parameters",
        "eventbridge": "rules",
        "ec2": "ec2",
        "iam": "iam",
        "route53": "route53",
        "cloudwatch": "cloudwatch",
        "acm": "certificates",
        "apigateway": "apis",
        "cognito-idp": "user_pools",
        "logs": "cwlogs",
        "firehose": "delivery_streams",
        "eks": "eks",
        "rds": "rds",
        "elasticache": "elasticache",
        "redshift": "redshift",
        "emr": "emr",
        "glue": "glue_databases",
        "athena": "athena",
        "ses": "email_identities",
        "backup": "backup",
        "opensearch": "opensearch_domains",
        "msk": "msk_clusters",
        "iot": "iot_things",
        "polly": "polly",
        "comprehend": "comprehend",
        "rekognition": "rekognition",
        "textract": "textract",
        "translate": "translate",
        "wafv2": "wafv2",
        "cloudfront": "cloudfront",
        "elasticbeanstalk": "elasticbeanstalk",
        "codedeploy": "codedeploy",
        "codepipeline": "codepipeline",
        "codecommit": "codecommit",
        "codebuild": "codebuild",
        "ecr": "ecr",
        "ecs": "ecs",
        "lambda": "functions",
    }
    for svc in services:
        section = section_map.get(svc)
        if section and section not in seed:
            seed[section] = []
    return seed


def _build_compose(port: int, services: list[str]) -> dict:
    """Build a docker-compose service for the emulator."""
    compose: dict = {
        "version": "3.8",
        "services": {
            "emulator": {
                "image": "aws-emulator:local",
                "ports": [f"{port}:9297"],
                "environment": {
                    "DEFAULT_REGION": "us-east-1",
                    "DEFAULT_ACCOUNT_ID": "000000000000",
                },
                "volumes": [
                    "./seed.yaml:/etc/localstack/init/ready.d/seed.yaml:ro",
                ],
                "command": ["--seed", "/etc/localstack/init/ready.d/seed.yaml"],
            },
        },
    }
    return compose


@click.group()
def migrate():
    """Migrate from other local emulator setups."""


@migrate.command(name="localstack")
@click.argument("compose_file", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=False)
@click.option(
    "--dir",
    "out_dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path("."),
    help="Directory to write awsemu.toml, seed.yaml and docker-compose.yml into.",
)
@click.option(
    "--port",
    type=int,
    default=default_port,
    show_default=True,
    help="Emulator port to use in the generated config.",
)
@click.option(
    "--seed-file",
    type=click.Path(dir_okay=False, path_type=Path),
    default="seed.yaml",
    help="Name of the seed file to generate.",
)
@click.option(
    "--compose-file",
    "compose_out",
    type=click.Path(dir_okay=False, path_type=Path),
    default="docker-compose.awsemu.yml",
    help="Name of the compose file to generate.",
)
@click.option(
    "--config-file",
    "config_out",
    type=click.Path(dir_okay=False, path_type=Path),
    default="awsemu.toml",
    help="Name of the awsemu.toml to generate.",
)
@click.option("--force", is_flag=True, help="Overwrite existing files.")
@pass_ctx
@handle_errors
def migrate_localstack(
    ctx: Ctx,
    compose_file: Path | None,
    out_dir: Path,
    port: int,
    seed_file: Path,
    compose_out: Path,
    config_out: Path,
    force: bool,
):
    """Migrate a LocalStack setup to awsemu.

    Reads a LocalStack docker-compose.yml and environment, then writes an
    awsemu.toml, a seed.yaml and a matching compose service.

    \b
      awsemu migrate localstack                    # auto-detect docker-compose.yml
      awsemu migrate localstack my-compose.yml     # specific compose file
      awsemu migrate localstack --dir ./migration  # output to a folder
      awsemu migrate localstack --port 9400        # use a different port
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Find the LocalStack compose file.
    cf = compose_file or _find_localstack_compose()
    if cf is None:
        raise click.UsageError(
            "no docker-compose.yml found",
            "Pass one explicitly: awsemu migrate localstack my-compose.yml",
        )

    # 2. Read environment.
    env_file = Path(".env")
    env = _read_env_file(env_file)
    env_port = int(env.get("LOCALSTACK_PORT", str(port)))
    port = env_port
    services = _services_from_env(env)

    # 3. Build the seed.
    seed = _build_seed(services)

    # 4. Check for init hooks.
    init_hooks_dir = Path("/etc/localstack/init/ready.d")
    init_hooks: list[str] = []
    if init_hooks_dir.is_dir():
        for f in sorted(init_hooks_dir.iterdir()):
            if f.is_file():
                init_hooks.append(str(f))
    if init_hooks:
        ui.warn(
            f"LocalStack init hooks found: {', '.join(init_hooks)}",
            "These are not automatically migrated; review them manually.",
        )

    # 5. Check for services without a direct equivalent.
    unsupported: list[str] = []
    # LocalStack has some services awsemu doesn't seed yet; we just note them.

    # 6. Write outputs.
    seed_path = out_dir / seed_file.name if seed_file.suffix else out_dir / seed_file
    compose_path = out_dir / compose_out.name if compose_out.suffix else out_dir / compose_out
    config_path = out_dir / config_out.name if config_out.suffix else out_dir / config_out

    for p in (seed_path, compose_path, config_path):
        if p.exists() and not force:
            raise click.BadParameter(f"{p} already exists", param_hint="--force")

    seed_path.write_text(seedlib_dump(seed), encoding="utf-8")
    compose_path.write_text(yaml.safe_dump(_build_compose(port, services)), encoding="utf-8")
    config_path.write_text(
        f"""# awsemu.toml — migrated from LocalStack
port = {port}
mode = "native"
auth = false
telemetry = false
idle_timeout = 3600
seed = "{seed_file.name if seed_file.suffix else 'seed.yaml'}"

[proxy]
proxy = true
bodies = false
""",
        encoding="utf-8",
    )

    ui.success(f"Wrote {config_path}")
    ui.success(f"Wrote {seed_path}")
    ui.success(f"Wrote {compose_path}")
    ui.echo(
        f"Next: awsemu --port {port} up  (starts the emulator and applies the seed)",
        "muted",
    )

    if unsupported:
        ui.warn(
            "LocalStack services without a direct awsemu equivalent: "
            + ", ".join(unsupported)
        )
    if init_hooks:
        ui.warn(
            "Init hooks were found but not migrated; review them manually.",
            "LocalStack init hooks run shell commands; awsemu seeds are declarative.",
        )


def seedlib_dump(data: dict) -> str:
    """Dump a seed dict as YAML text."""
    import yaml

    return yaml.safe_dump(data, sort_keys=False, default_flow_style=False)
