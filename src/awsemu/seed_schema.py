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
    "serverless_application_repository_applications": {"name", "description", "home_page_url", "labels", "readme_body", "readme_url", "semantic_version", "source_code_url", "spdx_license_id", "template_url"},
    "swf_domains": {"name", "workflow_execution_retention_period_in_days", "description", "arn"},
    "location_service_place_indexes": {"name", "data_source", "pricing_plan", "description", "tags", "index_arn"},
    "transcribe_transcription_jobs": {"name", "language_code", "media_format", "media", "output_bucket_name", "output_key", "model_name", "transcription_job_status"},
    "sagemaker_runtime_endpoints": {"name", "endpoint_config_name", "tags", "endpoint_status", "creation_time", "last_modified_time"},
    "personalize_runtime_campaigns": {"name", "solution_arn", "min_provisioned_tps", "campaign_config", "tags", "status"},
    "bedrock_data_automation_projects": {"name", "description", "tags"},
    "bedrock_agentcore_agent_runtimes": {"name", "agent_runtime_arn", "status", "description"},
    "iot_sitewise_assets": {"name", "asset_model_id", "description", "tags"},
    "greengrass_v2_core_devices": {"name", "thing_group_name", "deployment_configuration", "tags"},
    "iot_twinmaker_workspaces": {"name", "role", "description", "group_policy", "tags"},
    "eventbridge_v2_event_buses": {"name", "event_source_name", "policy", "tags"},
    "end_user_messaging_origination_numbers": {"name", "iso_country_code", "message_type", "two_channel_arn", "tags"},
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
