"""``awsemu`` — a friendly CLI for AWS Emulator."""

from __future__ import annotations

import importlib
import os
import sys
import difflib

import click
from click.shell_completion import CompletionItem

from . import __version__
from .commands._common import AliasedGroup
from .project import default_port

CONTEXT_SETTINGS = {"help_option_names": ["-h", "--help"], "max_content_width": 100}

# Commands are imported only when they run (or when --help lists them), so
# ``awsemu --version`` and completion don't pay for every module.
LAZY_COMMANDS: dict[str, str] = {
    # lifecycle
    "start": "lifecycle:start",
    "stop": "lifecycle:stop",
    "restart": "lifecycle:restart",
    "up": "lifecycle:up",
    "down": "lifecycle:down",
    "init": "lifecycle:init",
    "status": "lifecycle:status",
    "logs": "logs_:logs_cmd",
    # environment
    "env": "env:env",
    "exec": "env:exec_cmd",
    "shell": "env:shell",
    "aws": "env:aws_cmd",
    "whoami": "env:whoami",
    # setup & diagnostics
    "doctor": "doctor:doctor",
    "image": "image:image",
    "config": "mcp:config",
    "install": "install:install",
    "completion": "completion_:completion",
    # services
    "overview": "overview:overview",
    "s3": "s3:s3",
    "sqs": "sqs:sqs",
    "dynamodb": "dynamodb:dynamodb",
    "sns": "sns:sns",
    "lambda": "lambda_:lambda_",
    "secrets": "secrets:secrets",
    "ssm": "secrets:ssm",
    "kms": "kms:kms",
    "ses": "ses:ses",
    "appconfig": "appconfig:appconfig",
    "events": "events:events",
    "kinesis": "kinesis:kinesis",
    "iot": "iot:iot",
    "opensearch": "opensearch:opensearch",
    "msk": "msk:msk",
    "lex": "lex:lex",
    "polly": "polly:polly",
    "comprehend": "comprehend:comprehend",
    "rekognition": "rekognition:rekognition",
    "textract": "textract:textract",
    "translate": "translate:translate",
    "sts": "sts:sts",
    "cloudtrail": "cloudtrail:cloudtrail",
    "cloudcontrol": "cloudcontrol:cloudcontrol",
    "tags": "tags:tags",
    "ec2": "ec2:ec2",
    "elbv2": "elbv2:elbv2",
    "autoscaling": "autoscaling:autoscaling",
    "eks": "eks:eks",
    "batch": "batch:batch",
    "elasticbeanstalk": "elasticbeanstalk:elasticbeanstalk",
    "cloudfront": "cloudfront:cloudfront",
    "wafv2": "wafv2:wafv2",
    "route53resolver": "route53resolver:route53resolver",
    "servicediscovery": "cloud_map:cloud_map",
    "codebuild": "codebuild:codebuild",
    "codepipeline": "codepipeline:codepipeline",
    "codedeploy": "codedeploy:codedeploy",
    "codecommit": "codecommit:codecommit",
    "codeartifact": "codeartifact:codeartifact",
    "codeconnections": "codeconnections:code_connections",
    "verifiedpermissions": "verifiedpermissions:avp",
    "sso-admin": "identity_center:identity_center",
    "acm-pca": "private_ca:private_ca",
    "ds": "directory_service:directory_service",
    "ddb-streams": "dynamodbstreams:ddb_streams",
    "redshift": "redshift:redshift",
    "emr": "emr:emr",
    "managed-flink": "managed_flink:managed_flink",
    "mwaa": "mwaa:mwaa",
    "kinesisvideo": "kinesisvideo:kinesisvideo",
    "keyspaces": "keyspaces:keyspaces",
    "documentdb-elastic": "documentdb_elastic:documentdb_elastic",
    "neptune-graph": "neptune_graph:neptune_graph",
    "memorydb": "memorydb:memorydb",
    "mq": "mq:mq",
    "sagemaker": "sagemaker:sagemaker",
    "efs": "efs:efs",
    "ebs-direct": "ebs:ebs_direct",
    "backup": "backup:backup",
    "dlm": "dlm:dlm",
    "aws-config": "aws_config:aws_config",
    "guardduty": "guardduty:guardduty",
    "securityhub": "securityhub:securityhub",
    "synthetics": "synthetics:synthetics",
    "rum": "rum:rum",
    "budgets": "budgets:budgets",
    "detective": "detective:detective",
    "application-auto-scaling": "application_autoscaling:application_auto_scaling",
    "transfer-family": "transfer_family:transfer_family",
    "aurora-dsql": "aurora_dsql:aurora_dsql",
    "dax": "dax:dax",
    "iam-access-analyzer": "iam_access_analyzer:iam_access_analyzer",
    "price-list-api": "price_list_api:price_list_api",
    "resource-explorer": "resource_explorer:resource_explorer",
    "organizations": "organizations:organizations",
    "ecr-public": "ecr_public:ecr_public",
    "signer": "signer:signer",
    "iam-roles-anywhere": "iam_roles_anywhere:iam_roles_anywhere",
    "network-firewall": "network_firewall:network_firewall",
    "image-builder": "imagebuilder:image_builder",
    "lightsail": "lightsail:lightsail",
    "amplify": "amplify:amplify",
    "serverless-application-repository": "serverless_application_repository:serverless_application_repository",
    "swf": "swf:swf",
    "location-service": "location_service:location_service",
    "transcribe": "transcribe:transcribe",
    "sagemaker-runtime": "sagemaker_runtime:sagemaker_runtime",
    "personalize-runtime": "personalize_runtime:personalize_runtime",
    "bedrock-data-automation": "bedrock_data_automation:bedrock_data_automation",
    "bedrock-agentcore": "bedrock_agentcore:bedrock_agentcore",
    "iot-sitewise": "iot_sitewise:iot_sitewise",
    "greengrass-v2": "greengrass_v2:greengrass_v2",
    "iot-twinmaker": "iot_twinmaker:iot_twinmaker",
    "lambda-microvms": "lambda_microvms:lambda_microvms",
    "eventbridge-v2": "eventbridge_v2:eventbridge_v2",
    "end-user-messaging": "end_user_messaging:end_user_messaging",
    "firehose": "firehose:firehose",
    "stack": "stack:stack",
    "ecr": "ecr:ecr",
    "ecs": "ecs:ecs",
    "glue": "glue:glue",
    "athena": "athena:athena",
    "cwlogs": "cwlogs:cwlogs",
    "api": "apigw:api",
    "appsync": "appsync:appsync",
    "cognito": "cognito:cognito",
    "sfn": "sfn:sfn",
    "describe": "describe:describe",
    "call": "call:call",
    "ui": "ui:ui_cmd",
    "watch": "watch:watch",
    # state
    "seed": "seed:seed",
    "snapshot": "snapshot:snapshot",
    "compose": "compose:compose",
    "dev": "dev:dev",
    "event": "event:event",
    "reset": "reset:reset",
    "trace": "trace:trace_cmd",
    # infra as code
    "tf": "terraform:tf",
    "cdk": "cdk:cdk",
    # will it work, and the proxy
    "fidelity": "fidelity:fidelity",
    "check": "check:check",
    "coverage": "coverage:coverage",
    "issues": "issues:issues",
    "issue": "issue:issue",
    "proxy": "proxy:proxy",
    "bundle": "bundle:bundle",
    "shims": "shims:shims",
    "migrate": "migrate:migrate",
    "report": "report:report",
    "explain": "explain:explain",
    "iam": "iam:iam",
    "mcp": "mcp:mcp",
}


class LazyGroup(AliasedGroup):
    """The root group: knows its commands by name and imports each one on first use."""

    def list_commands(self, ctx):
        return sorted({*self.commands, *LAZY_COMMANDS})

    def shell_complete(self, ctx, incomplete):
        # Bash shows no help next to a name, so don't import every matching command just to read its summary.
        if not os.environ.get("_AWSEMU_COMPLETE", "").startswith("bash"):
            return super().shell_complete(ctx, incomplete)
        names = [CompletionItem(n) for n in self.list_commands(ctx) if n.startswith(incomplete)]
        return names + click.Command.shell_complete(self, ctx, incomplete)

    def lookup(self, ctx, cmd_name):
        if cmd_name not in self.commands and cmd_name in LAZY_COMMANDS:
            module, _, attr = LAZY_COMMANDS[cmd_name].partition(":")
            command = getattr(importlib.import_module(f".commands.{module}", __package__), attr)
            command.name = cmd_name  # override click's default name (from function)
            self.add_command(command, cmd_name)
        return super().lookup(ctx, cmd_name)

    def resolve_command(self, ctx, args):
        try:
            return super().resolve_command(ctx, args)
        except click.UsageError as exc:
            if "No such command" in str(exc):
                cmd_name = args[0] if args else ""
                all_cmds = sorted({*self.commands, *LAZY_COMMANDS})
                close = difflib.get_close_matches(cmd_name, all_cmds, n=3)
                hint = ""
                if close:
                    hint = f"  Did you mean: {', '.join(close)}?"
                ui.error(f"no such command '{cmd_name}'", hint)
                sys.exit(exitcodes.USAGE)
            raise


@click.group(cls=LazyGroup, context_settings=CONTEXT_SETTINGS)
@click.option(
    "-p",
    "--port",
    type=int,
    default=default_port,
    show_default="$AWSEMU_PORT, else awsemu.toml, else 9297",
    help="Port of the emulator instance to work with.",
)
@click.option("--plain", is_flag=True, envvar="AWSEMU_PLAIN", help="Plain text output (no colours or boxes).")
@click.version_option(__version__, "-V", "--version", prog_name="awsemu", is_flag=False, flag_value=True)
@click.pass_context
def cli(ctx: click.Context, port: int, plain: bool, version: bool | None = None):
    """A friendly CLI for AWS Emulator (https://github.com/aws/aws-emulator).

    \b
    Quick start:
      awsemu start                 # start in the background (binary or Docker)
      eval "$(awsemu env)"         # point this shell's AWS CLI/SDKs at it
      awsemu overview              # see what's inside
      awsemu stop
    """
    # Handle --version/--help before importing heavy modules.
    # Click's version_option invokes the group callback, so we check for version flags here.
    if version or (ctx.resilient_parsing and any(arg in ("-V", "--version") for arg in sys.argv)):
        from . import __version__
        click.echo(f"awsemu, version {__version__}")
        ctx.exit(0)
    
    # Imported here, not at the top, so `awsemu --version` and `--help` stay fast.
    from . import exitcodes, project, ui
    from .context import Ctx

    if plain or os.environ.get("NO_COLOR"):
        ui.set_plain(True)
    try:
        project.load()
    except project.ProjectError as exc:
        ui.error(str(exc), "Fix the file, or set AWSEMU_CONFIG to another one.")
        sys.exit(exitcodes.USAGE)
    ctx.obj = Ctx(port)


def main() -> None:
    cli(prog_name="awsemu")


if __name__ == "__main__":  # pragma: no cover
    main()
