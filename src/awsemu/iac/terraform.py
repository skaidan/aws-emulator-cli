"""Terraform parser: extracts resources from .tf files and .tfstate for seed generation."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import seed as seedlib

# Map Terraform resource types to seed sections
TF_TO_SEED = {
    # Core services
    "aws_s3_bucket": "buckets",
    "aws_s3_object": "objects",  # nested under buckets
    "aws_sqs_queue": "queues",
    "aws_dynamodb_table": "tables",
    "aws_sns_topic": "topics",
    "aws_sns_topic_subscription": "subscriptions",  # nested under topics
    "aws_secretsmanager_secret": "secrets",
    "aws_ssm_parameter": "parameters",
    "aws_kinesis_stream": "streams",
    "aws_lambda_function": "functions",
    "aws_kinesis_firehose_delivery_stream": "delivery_streams",
    "aws_sfn_state_machine": "state_machines",
    "aws_cloudwatch_event_rule": "rules",
    "aws_cloudwatch_event_target": "targets",  # nested under rules
    "aws_cloudwatch_metric_alarm": "alarms",
    "aws_rds_cluster": "redshift_clusters",  # close enough
    "aws_db_instance": "redshift_clusters",
    "aws_elasticache_cluster": "elasticache",
    "aws_elasticache_replication_group": "elasticache",
    "aws_ec2_vpc": "ec2_vpcs",
    "aws_subnet": "ec2_subnets",
    "aws_security_group": "ec2_security_groups",
    "aws_lb": "elbv2_load_balancers",
    "aws_lb_target_group": "elbv2_target_groups",
    "aws_autoscaling_group": "autoscaling_groups",
    "aws_elastic_beanstalk_application": "elasticbeanstalk_applications",
    "aws_elastic_beanstalk_environment": "elasticbeanstalk_environments",
    "aws_cloudfront_distribution": "cloudfront_distributions",
    "aws_wafv2_web_acl": "wafv2_web_acls",
    "aws_route53_resolver_endpoint": "route53resolver_endpoints",
    "aws_route53_resolver_rule": "route53resolver_rules",
    "aws_service_discovery_private_dns_namespace": "servicediscovery_namespaces",
    "aws_service_discovery_service": "servicediscovery_services",
    "aws_service_discovery_instance": "servicediscovery_instances",
    "aws_codebuild_project": "codebuild_projects",
    "aws_codepipeline": "codepipeline_pipelines",
    "aws_codedeploy_app": "codedeploy_applications",
    "aws_codedeploy_deployment_group": "codedeploy_deployment_groups",
    "aws_codeartifact_domain": "codeartifact_domains",
    "aws_codeartifact_repository": "codeartifact_repositories",
    "aws_codeconnections_connection": "codeconnections_connections",
    "aws_verifiedpermissions_policy_store": "verifiedpermissions_policy_stores",
    "aws_verifiedpermissions_policy": "verifiedpermissions_policies",
    "aws_acm_pca_certificate_authority": "acm_pca_certificate_authorities",
    "aws_ssoadmin_instance": "sso_admin_instances",
    "aws_directory_service_directory": "directory_service_directories",
    "aws_backup_vault": "backup_vaults",
    "aws_batch_job_queue": "batch_job_queues",
    "aws_dax_cluster": "dax_clusters",
    "aws_detective_graph": "detective_graphs",
    "aws_dlm_lifecycle_policy": "dlm_policies",
    "aws_kms_key": "kms_keys",
    "aws_s3control_bucket": "table_buckets",
    "aws_s3tables_table": "s3_tables",
    "aws_s3vectors_bucket": "vector_buckets",
    "aws_s3vectors_index": "vector_indexes",
    "aws_appconfig_application": "appconfig",
    "aws_scheduler_schedule": "schedules",
    "aws_scheduler_schedule_group": "schedules",  # same
    "aws_pipes_pipe": "pipes",
    "aws_cloudwatch_log_group": "awslogs",
    "aws_iam_role": "iam_roles",
    "aws_iam_policy": "iam_policies",
    "aws_iam_user": "iam_users",
    "aws_iam_group": "iam_groups",
    "aws_iam_instance_profile": "iam_instance_profiles",
}

# Resource types that don't map to seed sections (yet)
IGNORED_TYPES = {
    "aws_iam_access_key",
    "aws_iam_policy_attachment",
    "aws_iam_role_policy_attachment",
    "aws_security_group_rule",
    "aws_network_acl",
    "aws_route_table",
    "aws_internet_gateway",
    "aws_nat_gateway",
    "aws_vpc_endpoint",
    "aws_vpc_peering_connection",
    "aws_route53_record",
    "aws_route53_zone",
    "aws_acm_certificate",
    "aws_cognito_user_pool",
    "aws_cognito_user_pool_client",
    "aws_lambda_permission",
    "aws_cloudwatch_dashboard",
    "aws_cloudwatch_log_resource_policy",
    "aws_iam_user",
    "aws_iam_group",
    "aws_iam_policy",
}

# Simple HCL parser for basic Terraform files
HCL_BLOCK_RE = re.compile(
    r'(resource|data|module|variable|output|locals|provider|terraform|backend)\s+"([^"]+)"\s*"([^"]+)"\s*{([^}]+)}',
    re.MULTILINE | re.DOTALL
)

ATTR_RE = re.compile(r'(\w+)\s*=\s*([^\n]+)')
HEREDOC_RE = re.compile(r'<<[-~]?\s*(\w+)\n(.*?)\n\s*\1', re.DOTALL)


def parse_hcl_file(filepath: Path) -> dict[str, Any]:
    """Parse a single .tf file and return extracted resources."""
    text = filepath.read_text(encoding="utf-8")
    resources = {}

    # Remove comments
    text = re.sub(r'#.*', '', text)
    text = re.sub(r'//.*', '', text)

    # Handle heredocs first
    def replace_heredoc(match):
        return f'"{match.group(2).replace("\n", "\\n")}"'
    text = HEREDOC_RE.sub(replace_heredoc, text)

    # Find all resource blocks
    for match in re.finditer(r'resource\s+"([^"]+)"\s+"([^"]+)"\s*{([^}]+)}', text, re.DOTALL):
        resource_type = match.group(1)
        resource_name = match.group(2)
        body = match.group(3)

        if resource_type in IGNORED_TYPES:
            continue

        attrs = {}
        for attr_match in ATTR_RE.finditer(body):
            key = attr_match.group(1).strip()
            value = attr_match.group(2).strip()
            # Clean up value
            value = value.rstrip(',').strip()
            # Remove quotes
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            elif value.startswith('${') and value.endswith('}'):
                # Keep references as-is
                pass
            attrs[key] = value

        if resource_type not in resources:
            resources[resource_type] = {}
        resources[resource_type][resource_name] = attrs

    # Handle modules
    for match in re.finditer(r'module\s+"([^"]+)"\s*{([^}]+)}', text, re.DOTALL):
        module_name = match.group(1)
        body = match.group(2)
        # Could parse module sources and nested resources
        pass

    return resources


def parse_state_file(state_path: Path) -> dict[str, Any]:
    """Parse a .tfstate file for deployed resources."""
    data = json.loads(state_path.read_text(encoding="utf-8"))
    resources = {}

    for res in data.get("resources", []):
        rtype = res.get("type")
        if rtype in IGNORED_TYPES:
            continue
        for instance in res.get("instances", []):
            attrs = instance.get("attributes", {})
            name = attrs.get("name") or attrs.get("id") or ""
            if rtype not in resources:
                resources[rtype] = {}
            resources[rtype][name] = attrs

    return resources


def terraform_to_seed(resources: dict[str, dict[str, dict]]) -> dict[str, list]:
    """Convert parsed Terraform resources to seed format."""
    seed_data = {}

    for rtype, instances in resources.items():
        section = TF_TO_SEED.get(rtype)
        if not section:
            continue

        if section not in seed_data:
            seed_data[section] = []

        for name, attrs in instances.items():
            entry = {"name": name}
            # Map attributes based on resource type
            entry.update(map_attributes(rtype, attrs))
            seed_data[section].append(entry)

    return seed_data


def map_attributes(rtype: str, attrs: dict[str, Any]) -> dict[str, Any]:
    """Map Terraform attributes to seed fields."""
    result = {}

    if rtype == "aws_s3_bucket":
        result["name"] = attrs.get("bucket", "")
        if "versioning" in attrs:
            result["versioning"] = attrs["versioning"].get("enabled", False)
        if "server_side_encryption_configuration" in attrs:
            result["encryption"] = True

    elif rtype == "aws_sqs_queue":
        result["name"] = attrs.get("name", "")
        if "fifo_queue" in attrs:
            result["fifo"] = attrs["fifo_queue"]
        if "visibility_timeout_seconds" in attrs:
            result["visibility_timeout"] = int(attrs["visibility_timeout_seconds"])

    elif rtype == "aws_dynamodb_table":
        result["name"] = attrs.get("name", "")
        for attr in ["hash_key", "range_key"]:
            if attr in attrs:
                result[attr] = attrs[attr]

    elif rtype == "aws_sns_topic":
        result["name"] = attrs.get("name", "")
        if "fifo_topic" in attrs:
            result["fifo"] = attrs["fifo_topic"]

    elif rtype == "aws_secretsmanager_secret":
        result["name"] = attrs.get("name", "")
        if "description" in attrs:
            result["description"] = attrs["description"]

    elif rtype == "aws_ssm_parameter":
        result["name"] = attrs.get("name", "")
        result["value"] = attrs.get("value", "")
        result["type"] = attrs.get("type", "String")

    elif rtype == "aws_kinesis_stream":
        result["name"] = attrs.get("name", "")
        if "shard_count" in attrs:
            result["shards"] = int(attrs["shard_count"])

    elif rtype == "aws_lambda_function":
        result["name"] = attrs.get("function_name", "")
        result["code"] = attrs.get("filename", "")
        result["handler"] = attrs.get("handler", "")
        result["runtime"] = attrs.get("runtime", "")
        if "timeout" in attrs:
            result["timeout"] = int(attrs["timeout"])
        if "memory_size" in attrs:
            result["memory"] = int(attrs["memory_size"])

    elif rtype == "aws_sfn_state_machine":
        result["name"] = attrs.get("name", "")
        result["definition"] = attrs.get("definition", "{}")

    elif rtype == "aws_cloudwatch_metric_alarm":
        result["name"] = attrs.get("alarm_name", "")
        result["namespace"] = attrs.get("namespace", "")
        result["metric"] = attrs.get("metric_name", "")
        if "threshold" in attrs:
            result["threshold"] = float(attrs["threshold"])

    # Add more mappings as needed...

    return result


def parse_directory(path: Path, modules: list[str] | None = None) -> dict[str, list]:
    """Parse a Terraform directory and return seed-formatted resources."""
    all_resources = {}

    # Parse .tf files
    for tf_file in path.rglob("*.tf"):
        if modules and not any(m in str(tf_file) for m in modules):
            continue
        resources = parse_hcl_file(tf_file)
        for rtype, instances in resources.items():
            if rtype not in all_resources:
                all_resources[rtype] = {}
            all_resources[rtype].update(instances)

    # Parse .tfstate files for deployed state
    for state_file in path.rglob("*.tfstate*"):
        state_resources = parse_state_file(state_file)
        for rtype, instances in state_resources.items():
            if rtype not in all_resources:
                all_resources[rtype] = {}
            all_resources[rtype].update(instances)

    return terraform_to_seed(all_resources)