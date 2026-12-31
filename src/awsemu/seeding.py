"""Applying and exporting seeds through the service registry, and the saved snapshots
(a snapshot is an exported seed plus ``snapshot.json``). No printing: the commands, the
pytest plugin and snapshots show the results their own way."""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, cast

from . import __version__, errors, services
from . import seed as seedlib
from .paths import cli_root

# What others point at first: queues and streams, then functions, then the wiring.
APPLY_ORDER = (
    "buckets",
    "queues",
    "tables",
    "streams",
    "secrets",
    "parameters",
    "kms_keys",
    "repositories",
    "glue_databases",
    "certificates",
    "hosted_zones",
    "email_identities",
    "appconfig",
    "user_pools",
    "functions",
    "delivery_streams",
    "apis",
    "state_machines",
    "topics",
    "rules",
    "schedules",
    "pipes",
    "alarms",
    "sampling_rules",
    "table_buckets",
    "vector_buckets",
    "codecommit_repositories",
    "eks_clusters",
    "redshift_clusters",
    "mwaa_environments",
    "kinesis_video_streams",
    "keyspaces_keyspaces",
    "neptune_graphs",
    "memorydb_clusters",
    "amazon_mq_brokers",
    "aurora_dsql_clusters",
    "iam_access_analyzers",
    "ecr_public_repositories",
    "signer_signing_profiles",
    "resource_explorer_indexes",
    "organizations_accounts",
    "iam_roles_anywhere_profiles",
    "imagebuilder_pipelines",
    "lightsail_instances",
    "amplify_apps",
    "serverless_application_repository_applications",
    "swf_domains",
    "location_service_place_indexes",
    "transcribe_transcription_jobs",
    "sagemaker_runtime_endpoints",
    "personalize_runtime_campaigns",
    "bedrock_data_automation_projects",
    "bedrock_agentcore_agent_runtimes",
    "iot_sitewise_assets",
    "greengrass_v2_core_devices",
    "iot_twinmaker_workspaces",
    "eventbridge_v2_event_buses",
    "end_user_messaging_origination_numbers",
    "ec2_vpcs",
    "ec2_subnets",
    "ec2_security_groups",
    "elbv2_load_balancers",
    "elbv2_target_groups",
    "autoscaling_groups",
    "elasticbeanstalk_applications",
    "elasticbeanstalk_environments",
    "cloudfront_distributions",
    "wafv2_web_acls",
    "route53resolver_endpoints",
    "route53resolver_rules",
    "servicediscovery_namespaces",
    "servicediscovery_services",
    "servicediscovery_instances",
    "codebuild_projects",
    "codepipeline_pipelines",
    "codedeploy_applications",
    "codedeploy_deployment_groups",
    "codeartifact_domains",
    "codeartifact_repositories",
    "codeconnections_connections",
    "verifiedpermissions_policy_stores",
    "verifiedpermissions_policies",
    "acm_pca_certificate_authorities",
    "sso_admin_instances",
    "directory_service_directories",
    "backup_vaults",
    "batch_job_queues",
    "dax_clusters",
    "detective_graphs",
    "dlm_policies",
    "emr_clusters",
    "managed_flink_applications",
    "documentdb_elastic_clusters",
    "sagemaker_notebooks",
    "efs_file_systems",
    "guardduty_detectors",
    "securityhub_hub",
    "synthetics_canaries",
    "rum_app_monitors",
    "budgets_budgets",
    "network_firewall_firewalls",
    "application_auto_scaling_scalable_targets",
    "transfer_family_servers",
    "lex_bots",
    "polly_voices",
    "comprehend_entity_recognizers",
    "rekognition_collections",
    "translate_terminologies",
    "appsync_apis",
    "iot_things",
    "private_ca_certificate_authorities",
    "ebs_snapshots",
    "config_configuration_recorders",
)


class Report:
    """One ``[kind, name, result, detail]`` row per resource; result is created, updated, unchanged or failed."""

    def __init__(self, say: Callable[[str], None] | None = None):
        self.rows: list[list[str]] = []
        self.failures = 0
        self.say = say or (lambda message: None)
        """Progress for slow steps (installing a function's requirements)."""

    def add(self, kind: str, name: str, result: str, detail: str = "") -> None:
        if result == "failed":
            self.failures += 1
        self.rows.append([kind, name, result, detail])


def apply(seed: seedlib.Seed, port: int, say: Callable[[str], None] | None = None) -> Report:
    """Create or update what ``seed`` lists in the emulator on ``port``; never deletes."""
    report = Report(say)
    by_section = services.seed_sections()
    for section in APPLY_ORDER:
        hook = by_section[section].apply
        if seed.section(section) and hook:  # every seed section has one (tests/test_services_registry.py)
            hook(seed, port, report)
    return report


def export(
    port: int, sections: set[str], objects_dir: Path | None, out_dir: Path, include_secrets: bool
) -> tuple[dict[str, Any], list[str]]:
    """The emulator's ``sections`` as seed data, and notes on what was left out."""
    data: dict[str, Any] = {"version": seedlib.VERSION}
    opts = seedlib.ExportOptions(objects_dir, out_dir, include_secrets)
    by_section = services.seed_sections()
    for section in seedlib.SECTIONS:
        hook = by_section[section].export
        if section in sections and hook:
            items = hook(port, opts)
            if items:
                data[section] = items
    return data, opts.notes


@dataclass(frozen=True)
class SavedSnapshot:
    """One saved snapshot, from its ``snapshot.json`` (``awsemu snapshot ls``)."""

    name: str
    created_at: str | None = None
    port: int | None = None
    emulator_version: str | None = None
    counts: dict[str, int] = field(default_factory=dict)
    secrets: bool | None = None
    """Whether it holds secret values in plain text."""
    path: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def snapshots_dir() -> Path:
    return cli_root() / "snapshots"


def snapshot_meta(folder: Path) -> dict[str, Any]:
    try:
        return cast(dict[str, Any], json.loads((folder / "snapshot.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def _saved(folder: Path) -> SavedSnapshot:
    meta = snapshot_meta(folder)
    return SavedSnapshot(
        name=folder.name,
        path=str(folder),
        created_at=meta.get("created_at"),
        port=meta.get("port"),
        emulator_version=meta.get("emulator_version"),
        counts=meta.get("counts", {}),
        secrets=meta.get("secrets"),
    )


def list_snapshots(root: Path | None = None) -> list[SavedSnapshot]:
    """The snapshots saved in ``root`` (default: :func:`snapshots_dir`), by name."""
    root = root or snapshots_dir()
    folders = sorted(p for p in root.iterdir() if (p / "seed.yaml").is_file()) if root.is_dir() else []
    return [_saved(folder) for folder in folders]


NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def snapshot_folder(root: Path | None, name: str) -> Path:
    """Where snapshot ``name`` lives; a :class:`errors.UsageError` if the name isn't a safe folder name."""
    if not NAME_RE.match(name):
        raise errors.UsageError("use letters, digits, '.', '_' and '-' (up to 64)")
    return (root or snapshots_dir()) / name


def installed_version() -> str | None:
    """The installed emulator's version, or None when it can't be told."""
    from .fidelity import installed_version as installed

    try:
        return installed()
    except Exception:  # only informative
        return None


def save_snapshot(
    port: int, name: str, root: Path | None = None, *, secrets: bool = True, force: bool = False
) -> SavedSnapshot:
    """Save everything in the emulator on ``port`` as snapshot ``name`` (what ``awsemu snapshot save`` does).

    What was left out (notes) is in ``snapshot.json``, see :func:`snapshot_meta`.
    """
    folder = snapshot_folder(root, name)
    if folder.exists() and not force:
        raise errors.RuntimeErrorWithHint(f"snapshot '{name}' already exists ({folder})", "Use --force to replace it.")
    staging = folder.with_name(f".{name}.saving")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        data, notes = export(port, set(seedlib.SECTIONS), staging / "files", staging, secrets)
        text = (
            f"# awsemu snapshot '{name}', saved from port {port} on "
            f"{dt.datetime.now().strftime('%Y-%m-%d %H:%M')}.\n"
            f"# Restore it with: awsemu snapshot restore {name}\n"
        ) + seedlib.dump(data)
        (staging / "seed.yaml").write_text(text, encoding="utf-8")
        counts = {k: len(v) for k, v in data.items() if isinstance(v, list)}
        has_secrets = bool(data.get("secrets")) or any(
            p.get("type") == "SecureString" for p in data.get("parameters", [])
        )
        meta = {
            "name": name,
            "created_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "port": port,
            "emulator_version": installed_version(),
            "awsemu_version": __version__,
            "counts": counts,
            "secrets": has_secrets,
            "notes": notes,
        }
        (staging / "snapshot.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        seedlib.load_file(staging / "seed.yaml")  # it must apply later: check it now
        if folder.exists():
            shutil.rmtree(folder)
        staging.rename(folder)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return _saved(folder)
