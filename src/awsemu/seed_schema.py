"""The seed format's constants, result and option types, and error class (no yaml: the registry imports it)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import errors

VERSION = 1
SECTIONS = (
    "buckets",
    "queues",
    "tables",
    "topics",
    "secrets",
    "parameters",
    "streams",
    "functions",
    "delivery_streams",
    "state_machines",
    "rules",
    "apis",
    "user_pools",
    "kms_keys",
    "repositories",
    "glue_databases",
    "certificates",
    "hosted_zones",
    "email_identities",
    "appconfig",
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
PARAM_TYPES = ("String", "SecureString", "StringList")
KEY_TYPES = {"S", "N", "B"}

FIELDS = {
    "buckets": {"name", "objects"},
    "objects": {"key", "content", "json", "from"},
    "queues": {"name", "fifo", "content_dedup", "visibility_timeout", "delay", "dlq", "max_receive"},
    "tables": {"name", "pk", "sk", "items", "items_from"},
    "topics": {"name", "fifo", "subscriptions"},
    "subscriptions": {"sqs", "lambda", "raw", "filter"},
    "secrets": {"name", "value", "description"},
    "parameters": {"name", "value", "type", "description"},
    "streams": {"name", "shards", "retention_hours"},
    "functions": {"name", "code", "handler", "runtime", "env", "timeout", "memory", "description", "triggers", "deps"},
    "delivery_streams": {"name", "source", "s3", "role"},
    "delivery_s3": {"bucket", "prefix", "buffer_seconds", "buffer_mb", "compression"},
    "triggers": {"sqs", "kinesis", "batch_size", "enabled", "starting_position"},
    "state_machines": {"name", "definition", "express"},
    "rules": {"name", "bus", "description", "pattern", "schedule", "enabled", "targets"},
    "apis": {"name", "function", "openapi", "type", "stage"},
    "user_pools": {"name", "clients", "users", "identity_pool"},
    "email_identities": {"name"},
    "glue_databases": {"name", "description", "tables"},
    "glue_tables": {"name", "location", "format", "header", "columns", "partitions"},
    "repositories": {"name", "scan_on_push", "tag_mutability", "lifecycle_policy"},
    "certificates": {"domain", "alternative_names", "validation"},
    "hosted_zones": {"name", "private", "vpc", "records"},
    "records": {"name", "type", "ttl", "values"},
    "alarms": {
        "name",
        "namespace",
        "metric",
        "dimensions",
        "statistic",
        "period",
        "threshold",
        "comparison",
        "evaluation_periods",
        "actions",
        "description",
    },
    "sampling_rules": {
        "name",
        "priority",
        "fixed_rate",
        "reservoir_size",
        "service_name",
        "service_type",
        "host",
        "http_method",
        "url_path",
        "resource_arn",
    },
    "table_buckets": {"name", "namespaces"},
    "namespaces": {"name", "tables"},
    "s3_tables": {"name", "format"},
    "vector_buckets": {"name", "indexes"},
    "vector_indexes": {"name", "dimension", "distance", "data_type"},
    "appconfig": {"name", "description", "environments", "profiles"},
    "profiles": {"name", "type", "content", "content_type"},
    "kms_keys": {"aliases", "description", "key_spec", "key_usage", "policy"},
    "schedules": {"name", "group", "expression", "timezone", "enabled", "description", "target", "input", "role"},
    "pipes": {"name", "source", "target", "filter", "enabled", "description", "role"},
    "users": {"email", "password", "password_env", "attributes"},
    "targets": {"sqs", "lambda", "sns", "stepfunctions", "kinesis", "input"},
    "appsync_apis": {"name", "authentication_type", "schemas", "resolvers", "datasources"},
    "opensearch_domains": {"name", "engine_version", "cluster_config", "ebs_options"},
    "msk_clusters": {"name", "kafka_version", "number_of_broker_nodes", "broker_node_group_info"},
    "iot_things": {"name", "thing_type", "attributes"},
    "trails": {"name", "s3_bucket", "s3_prefix", "sns_topic", "include_global_service_events", "is_multi_region_trail"},
    "codecommit_repositories": {"name"},
    "eks_clusters": {"name", "role_arn", "version"},
    "redshift_clusters": {"name", "node_type", "number_of_nodes", "master_username", "master_user_password"},
    "mwaa_environments": {"name", "environment_class", "execution_role_arn", "airflow_version", "dag_s3_path"},
    "kinesis_video_streams": {"name", "stream_type", "data_retention_in_hours", "kms_key_id", "device_name"},
    "keyspaces_keyspaces": {"name"},
    "neptune_graphs": {"name", "instance_type", "replication_factor"},
    "memorydb_clusters": {"name", "node_type", "num_nodes", "acl_name", "subnet_group_name"},
    "amazon_mq_brokers": {"name", "broker_type", "deployment_mode", "publicly_accessible", "engine_version", "host_instance_type", "users"},
    "aurora_dsql_clusters": {"name", "replica_count"},
    "iam_access_analyzers": {"name", "type"},
    "ecr_public_repositories": {"name", "image_tag_mutability", "image_scanning_configuration"},
    "signer_signing_profiles": {"name", "platform", "signature_validity_period"},
    "resource_explorer_indexes": {"name", "type", "client_token"},
    "organizations_accounts": {"name", "email", "role_name"},
    "iam_roles_anywhere_profiles": {"name", "role_arn", "trust_arn"},
    "imagebuilder_pipelines": {"name", "image_recipe_arn", "infrastructure_configuration_arn", "distribution_configuration_arn", "tests", "schedule", "status", "description", "tags"},
    "lightsail_instances": {"name", "blueprint_id", "bundle_id", "availability_zone", "user_data", "key_pair_name", "tags"},
    "amplify_apps": {"name", "repository", "oauth_token", "access_token", "description", "environment_variables", "enable_auto_branch_creation", "build_spec", "tags"},
    "codebuild_projects": {"name", "source", "artifacts", "cache", "environment", "service_role", "timeout_in_minutes", "queued_timeout_in_minutes", "encryption_key", "tags"},
    "codepipeline_pipelines": {"name", "role_arn", "artifact_store", "stages", "version"},
    "codedeploy_applications": {"name"},
    "codedeploy_deployment_groups": {"application_name", "deployment_group_name", "deployment_config_name", "ec2_tag_filters", "on_premises_instance_tag_filters", "auto_scaling_groups", "service_role_arn"},
    "codeartifact_domains": {"name", "encryption_key", "tags"},
    "codeartifact_repositories": {"domain", "name", "description", "upstreams", "external_connections"},
    "codeconnections_connections": {"name", "provider_type", "host_arn", "tags"},
    "verifiedpermissions_policy_stores": {"name", "description"},
    "verifiedpermissions_policies": {"name", "policy_store_id", "definition", "type"},
    "acm_pca_certificate_authorities": {"name", "type", "certificate_authority_configuration", "tags"},
    "sso_admin_instances": {"name"},
    "directory_service_directories": {"name", "short_name", "password", "description", "size", "vpc_settings", "tags"},
    "ec2_vpcs": {"vpc_id", "cidr_block", "instance_tenancy", "enable_dns_support", "enable_dns_hostnames", "tags"},
    "ec2_subnets": {"subnet_id", "vpc_id", "cidr_block", "availability_zone", "availability_zone_id", "map_public_ip_on_launch", "tags"},
    "ec2_security_groups": {"group_id", "description", "vpc_id", "tags"},
    "elbv2_load_balancers": {"name", "arn", "scheme", "type", "subnets", "security_groups", "ip_address_type"},
    "elbv2_target_groups": {"name", "arn", "protocol", "port", "vpc_id", "health_check_path", "healthy_threshold_count", "unhealthy_threshold_count", "matcher"},
    "autoscaling_groups": {"name", "launch_configuration_name", "launch_template", "mixed_instances_policy", "min_size", "max_size", "desired_capacity", "availability_zones", "vpc_zone_identifier", "health_check_type", "health_check_grace_period", "service_linked_role_arn", "tags"},
    "elasticbeanstalk_applications": {"name", "description"},
    "elasticbeanstalk_environments": {"name", "application_name", "solution_stack_name", "version_label", "template_name", "tier", "option_settings", "tags"},
    "cloudfront_distributions": {"id", "comment", "default_root_object", "enabled", "price_class", "viewer_protocol_policy", "origins", "default_cache_behavior", "cache_behaviors", "custom_error_responses", "logging", "web_acl_id", "http_version", "is_ipv6_enabled"},
    "wafv2_web_acls": {"name", "scope", "description", "default_action", "rules", "visibility_config", "tags"},
    "route53resolver_endpoints": {"id", "name", "direction", "ip_addresses", "security_group_ids", "tags"},
    "route53resolver_rules": {"id", "name", "rule_type", "domain_name", "target_ips", "resolver_endpoint_id", "tags"},
    "servicediscovery_namespaces": {"name", "type", "description", "properties", "tags"},
    "servicediscovery_services": {"namespace_id", "name", "description", "dns_config", "health_check_custom_config", "health_check_config", "tags"},
    "servicediscovery_instances": {"namespace_id", "service_id", "instance_id", "attributes"},
    "backup_vaults": {"name", "encryption_key_arn", "tags"},
    "batch_job_queues": {"name", "state", "priority", "compute_environment_order", "tags"},
    "dax_clusters": {"name", "node_type", "replication_factor", "availability_zones", "subnet_group", "security_group_ids", "tags"},
    "detective_graphs": {"graph_arn", "tags"},
    "dlm_policies": {"name", "description", "state", "policy_details", "tags"},
    "emr_clusters": {"name", "release_label", "applications", "service_role", "instance_groups", "configurations", "bootstrap_actions", "tags"},
    "managed_flink_applications": {"name", "runtime_environment", "service_execution_role", "application_configuration", "tags"},
    "documentdb_elastic_clusters": {"name", "auth_type", "admin_user_name", "admin_user_password", "shard_count", "shard_instance_count", "subnet_ids", "vpc_security_group_ids", "tags"},
    "sagemaker_notebooks": {"name", "instance_type", "role_arn", "lifecycle_config_name", "subnet_id", "security_group_ids", "direct_internet_access", "tags"},
    "efs_file_systems": {"file_system_id", "creation_token", "performance_mode", "encrypted", "throughput_mode", "provisioned_throughput", "tags"},
    "guardduty_detectors": {"detector_id", "enable", "finding_publishing_frequency", "data_sources", "tags"},
    "securityhub_hub": {"enable", "control_finding_generator", "auto_enable_controls", "tags"},
    "synthetics_canaries": {"name", "code", "execution_role_arn", "schedule", "run_config", "success_retention_period", "failure_retention_period", "tags"},
    "rum_app_monitors": {"name", "domain", "app_monitor_configuration", "custom_events", "tags"},
    "budgets_budgets": {"name", "budget_limit", "time_unit", "budget_type", "cost_filters", "notifications", "tags"},
    "network_firewall_firewalls": {"name", "firewall_policy_arn", "vpc_id", "subnet_mappings", "delete_protection", "subnet_change_protection", "firewall_policy_change_protection", "tags"},
    "application_auto_scaling_scalable_targets": {"service_namespace", "resource_id", "scalable_dimension", "min_capacity", "max_capacity", "role_arn", "tags"},
    "transfer_family_servers": {"server_id", "domain", "endpoint_type", "host_key", "identity_provider_details", "logging_role", "protocols", "endpoint_details", "security_policy_name", "workflow_details", "tags"},
    "lex_bots": {"name", "bot_id", "description", "role_arn", "data_privacy", "idle_session_ttl_in_seconds", "bot_status", "tags"},
    "polly_voices": {"name", "language_code", "gender", "supported_engines"},
    "comprehend_entity_recognizers": {"name", "recognizer_arn", "language_code", "status"},
    "rekognition_collections": {"name", "tags"},
    "translate_terminologies": {"name", "description", "direction", "encryption_key", "tags"},
    "appsync_apis": {"name", "authentication_type", "schemas", "resolvers", "datasources"},
    "iot_things": {"name", "thing_type", "attributes"},
    "private_ca_certificate_authorities": {"name", "type", "certificate_authority_configuration", "tags"},
    "ebs_snapshots": {"snapshot_id", "volume_id", "description", "tags"},
    "config_configuration_recorders": {"name", "role_arn", "recording_group", "tags"},
}
APPCONFIG_TYPES = ("AWS.Freeform", "AWS.AppConfig.FeatureFlags")
API_TYPES = ("rest", "http")
TARGET_KINDS = ("sqs", "lambda", "sns", "stepfunctions", "kinesis")
# The ends of schedules and pipes: one of these keys, each a name (a queue, a function…) or an ARN.
SCHEDULE_TARGETS = ("queue", "function", "topic", "arn")
PIPE_SOURCES = ("queue", "stream", "table", "arn")
PIPE_TARGETS = ("queue", "function", "topic", "bus", "arn")
GLUE_FORMATS = ("csv", "json", "parquet")
CERTIFICATE_VALIDATIONS = ("DNS",)
RECORD_TYPES = ("A", "AAAA", "CAA", "CNAME", "MX", "NAPTR", "NS", "PTR", "SPF", "SRV", "TXT")  # not SOA
ALARM_STATISTICS = ("Average", "Sum", "Minimum", "Maximum", "SampleCount")
ALARM_COMPARISONS = (
    "GreaterThanOrEqualToThreshold",
    "GreaterThanThreshold",
    "LessThanThreshold",
    "LessThanOrEqualToThreshold",
)
ALARM_ACTIONS = ("topic", "arn")
TABLE_FORMATS = ("ICEBERG",)
VECTOR_DISTANCES = ("cosine", "euclidean")
VECTOR_DATA_TYPES = ("float32",)
MAX_VECTOR_DIMENSION = 4096
TAG_MUTABILITIES = ("MUTABLE", "IMMUTABLE")
COMPRESSIONS = ("UNCOMPRESSED", "GZIP", "ZIP", "Snappy", "HADOOP_SNAPPY")
STARTING_POSITIONS = ("TRIM_HORIZON", "LATEST")


@dataclass
class Problem:
    line: int | None
    path: str
    message: str

    def format(self, source: str) -> str:
        where = f"{source}:{self.line}" if self.line else source
        return f"{where}  {self.path}: {self.message}" if self.path else f"{where}  {self.message}"


class SeedError(errors.UsageError):
    def __init__(self, source: str, problems: list[Problem]):
        self.source = source
        self.problems = problems
        super().__init__("\n".join(p.format(source) for p in problems))


@dataclass
class ExportOptions:
    """What every service's ``export`` hook needs besides the port (``awsemu.services``)."""

    objects_dir: Path | None
    """Where binary or large objects and function code go; None skips them, with a note."""
    out_dir: Path
    """The seed file's folder: ``from`` paths are relative to it."""
    include_secrets: bool
    notes: list[str] = field(default_factory=list)
    """What was left out, and why."""


@dataclass
class ImportOptions:
    """What every service's ``seed_import`` hook needs besides the session (``awsemu.services``)."""

    region: str
    account: str
    """The real account's id: its ARNs are rewritten to the emulator's."""
    data: dict[str, Any]
    """The sections imported so far, so a section keeps only targets that exist locally."""
    notes: list[str] = field(default_factory=list)


@dataclass
class Seed:
    data: dict[str, Any]
    base_dir: Path
    source: str = "seed"
    warnings: list[str] = field(default_factory=list)

    def section(self, name: str) -> list[dict[str, Any]]:
        return self.data.get(name) or []

    def count(self) -> dict[str, int]:
        return {s: len(self.section(s)) for s in SECTIONS if self.section(s)}


# --------------------------------------------------------------------------- lines


def _fmt_path(path: tuple[Any, ...]) -> str:
    out = ""
    for part in path:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out