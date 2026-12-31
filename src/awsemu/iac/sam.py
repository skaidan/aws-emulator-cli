"""SAM parser: extracts resources from SAM template for seed generation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from .. import seed as seedlib

# Map SAM/CloudFormation resource types to seed sections
SAM_TO_SEED = {
    "AWS::S3::Bucket": "buckets",
    "AWS::SQS::Queue": "queues",
    "AWS::DynamoDB::Table": "tables",
    "AWS::SNS::Topic": "topics",
    "AWS::SecretsManager::Secret": "secrets",
    "AWS::SSM::Parameter": "parameters",
    "AWS::Kinesis::Stream": "streams",
    "AWS::Lambda::Function": "functions",
    "AWS::KinesisFirehose::DeliveryStream": "delivery_streams",
    "AWS::StepFunctions::StateMachine": "state_machines",
    "AWS::Events::Rule": "rules",
    "AWS::CloudWatch::Alarm": "alarms",
    "AWS::RDS::DBCluster": "redshift_clusters",
    "AWS::RDS::DBInstance": "redshift_clusters",
    "AWS::ElastiCache::CacheCluster": "elasticache",
    "AWS::ElastiCache::ReplicationGroup": "elasticache",
    "AWS::EC2::VPC": "ec2_vpcs",
    "AWS::EC2::Subnet": "ec2_subnets",
    "AWS::EC2::SecurityGroup": "ec2_security_groups",
    "AWS::ElasticLoadBalancingV2::LoadBalancer": "elbv2_load_balancers",
    "AWS::ElasticLoadBalancingV2::TargetGroup": "elbv2_target_groups",
    "AWS::AutoScaling::AutoScalingGroup": "autoscaling_groups",
    "AWS::ElasticBeanstalk::Application": "elasticbeanstalk_applications",
    "AWS::ElasticBeanstalk::Environment": "elasticbeanstalk_environments",
    "AWS::CloudFront::Distribution": "cloudfront_distributions",
    "AWS::WAFv2::WebACL": "wafv2_web_acls",
    "AWS::Route53Resolver::ResolverEndpoint": "route53resolver_endpoints",
    "AWS::Route53Resolver::ResolverRule": "route53resolver_rules",
    "AWS::ServiceDiscovery::PrivateDnsNamespace": "servicediscovery_namespaces",
    "AWS::ServiceDiscovery::Service": "servicediscovery_services",
    "AWS::CodeBuild::Project": "codebuild_projects",
    "AWS::CodePipeline::Pipeline": "codepipeline_pipelines",
    "AWS::CodeDeploy::Application": "codedeploy_applications",
    "AWS::CodeDeploy::DeploymentGroup": "codedeploy_deployment_groups",
    "AWS::CodeArtifact::Domain": "codeartifact_domains",
    "AWS::CodeArtifact::Repository": "codeartifact_repositories",
    "AWS::CodeConnections::Connection": "codeconnections_connections",
    "AWS::VerifiedPermissions::PolicyStore": "verifiedpermissions_policy_stores",
    "AWS::VerifiedPermissions::Policy": "verifiedpermissions_policies",
    "AWS::ACMPCA::CertificateAuthority": "acm_pca_certificate_authorities",
    "AWS::SSO::Instance": "sso_admin_instances",
    "AWS::DirectoryService::Directory": "directory_service_directories",
    "AWS::Backup::Vault": "backup_vaults",
    "AWS::Batch::JobQueue": "batch_job_queues",
    "AWS::DAX::Cluster": "dax_clusters",
    "AWS::Detective::Graph": "detective_graphs",
    "AWS::DLM::LifecyclePolicy": "dlm_policies",
    "AWS::KMS::Key": "kms_keys",
    "AWS::S3Tables::TableBucket": "table_buckets",
    "AWS::S3Tables::Table": "s3_tables",
    "AWS::S3Vectors::Bucket": "vector_buckets",
    "AWS::S3Vectors::Index": "vector_indexes",
    "AWS::AppConfig::Application": "appconfig",
    "AWS::Scheduler::Schedule": "schedules",
    "AWS::Scheduler::ScheduleGroup": "schedules",
    "AWS::Pipes::Pipe": "pipes",
    "AWS::Logs::LogGroup": "awslogs",
    "AWS::IAM::Role": "iam_roles",
    "AWS::IAM::Policy": "iam_policies",
    "AWS::IAM::User": "iam_users",
    "AWS::IAM::Group": "iam_groups",
    "AWS::IAM::InstanceProfile": "iam_instance_profiles",
}

IGNORED_TYPES = {
    "AWS::IAM::AccessKey",
    "AWS::IAM::PolicyAttachment",
    "AWS::IAM::RolePolicyAttachment",
    "AWS::EC2::SecurityGroupIngress",
    "AWS::EC2::SecurityGroupEgress",
    "AWS::EC2::NetworkAcl",
    "AWS::EC2::NetworkAclEntry",
    "AWS::EC2::Route",
    "AWS::EC2::RouteTable",
    "AWS::EC2::InternetGateway",
    "AWS::EC2::VPCGatewayAttachment",
    "AWS::EC2::NatGateway",
    "AWS::EC2::VPCEndpoint",
    "AWS::EC2::VPCPeeringConnection",
    "AWS::Route53::RecordSet",
    "AWS::Route53::HostedZone",
    "AWS::CertificateManager::Certificate",
    "AWS::Cognito::UserPool",
    "AWS::Cognito::UserPoolClient",
    "AWS::Lambda::Permission",
    "AWS::CloudWatch::Dashboard",
    "AWS::Logs::ResourcePolicy",
    "AWS::IAM::User",
    "AWS::IAM::Group",
    "AWS::IAM::Policy",
    "AWS::Lambda::Permission",
    "AWS::CloudWatch::Dashboard",
}


def load_sam_template(path: Path, template_file: str | None = None, parameters: dict[str, str] | None = None) -> dict[str, Any]:
    """Load and parse SAM template with parameter resolution."""
    template_path = path / (template_file or "template.yaml")
    if not template_path.exists():
        template_path = path / "template.yml"
    if not template_path.exists():
        raise FileNotFoundError(f"SAM template not found: {template_path}")

    content = template_path.read_text(encoding="utf-8")
    template = yaml.safe_load(content)

    # Resolve parameters
    parameters = parameters or {}
    template_parameters = template.get("Parameters", {})
    resolved_params = {}
    for name, param_def in template_parameters.items():
        if name in parameters:
            resolved_params[name] = parameters[name]
        elif "Default" in param_def:
            resolved_params[name] = param_def["Default"]
        else:
            resolved_params[name] = ""

    # Store for reference resolution
    return {
        "template": template,
        "parameters": resolved_params,
    }


def resolve_ref(value: Any, params: dict[str, str], resources: dict[str, Any]) -> Any:
    """Resolve CloudFormation Ref/Ref-like intrinsic functions."""
    if isinstance(value, dict):
        if "Ref" in value:
            ref = value["Ref"]
            if ref in params:
                return params[ref]
            # Could resolve to resource ARN/name
            return f"{{Ref:{ref}}}"
        if "Fn::GetAtt" in value:
            return f"{{Fn::GetAtt:{value['Fn::GetAtt']}}}"
        if "Fn::Sub" in value:
            return value["Fn::Sub"]
        if "Fn::Join" in value:
            return value["Fn::Join"]
        if "Fn::GetAZs" in value:
            return value["Fn::GetAZs"]
    return value


def resolve_template(template_data: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    """Resolve all intrinsic functions in the template."""
    def resolve_obj(obj):
        if isinstance(obj, dict):
            if len(obj) == 1:
                key = list(obj.keys())[0]
                if key.startswith("Fn::") or key == "Ref":
                    return resolve_ref(obj, template_data.get("parameters", {}), {})
            return {k: resolve_obj(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [resolve_obj(item) for item in obj]
        return obj

    result = {}
    for key, value in obj.items():
        result[key] = resolve_obj(value)
    return result


def sam_to_seed(resources: dict[str, dict]) -> dict[str, list]:
    """Convert parsed SAM resources to seed format."""
    result = {}

    for logical_id, resource in resources.items():
        rtype = resource.get("Type")
        if rtype in ["AWS::Serverless::Function", "AWS::Serverless::Api", "AWS::Serverless::Table"]:
            # SAM-specific types
            if rtype == "AWS::Serverless::Function":
                section = "functions"
            elif rtype == "AWS::Serverless::Api":
                section = "apis"
            elif rtype == "AWS::Serverless::Table":
                section = "tables"
            else:
                continue
        elif resource.get("Type") in SAM_TO_SEED:
            section = SAM_TO_SEED[resource["Type"]]
        else:
            continue

        if section not in result:
            result[section] = []

        props = resource.get("Properties", {})
        entry = {"name": resource.get("LogicalId", "")}
        entry.update(map_sam_properties(rtype or resource.get("Type"), props))
        result[section].append(entry)

    return result


def map_sam_properties(rtype: str, props: dict[str, Any]) -> dict[str, Any]:
    """Map SAM/CloudFormation properties to seed fields."""
    result = {}

    if rtype in ("AWS::S3::Bucket", "AWS::S3::Bucket"):
        result["name"] = props.get("BucketName", "")
        if "VersioningConfiguration" in props:
            result["versioning"] = props["VersioningConfiguration"].get("Status") == "Enabled"

    elif rtype in ("AWS::SQS::Queue", "AWS::SQS::Queue"):
        result["name"] = props.get("QueueName", "")
        if "FifoQueue" in props:
            result["fifo"] = props["FifoQueue"]

    elif rtype in ("AWS::DynamoDB::Table", "AWS::Serverless::Table"):
        result["name"] = props.get("TableName", "")
        if "KeySchema" in props:
            for ks in props["KeySchema"]:
                if ks["KeyType"] == "HASH":
                    result["pk"] = ks["AttributeName"]
                elif ks["KeyType"] == "RANGE":
                    result["sk"] = ks["AttributeName"]

    elif rtype in ("AWS::SNS::Topic", "AWS::SNS::Topic"):
        result["name"] = props.get("TopicName", "")
        if "FifoTopic" in props:
            result["fifo"] = props["FifoTopic"]

    elif rtype in ("AWS::SecretsManager::Secret", "AWS::SecretsManager::Secret"):
        result["name"] = props.get("Name", "")
        if "Description" in props:
            result["description"] = props["Description"]

    elif rtype in ("AWS::SSM::Parameter", "AWS::SSM::Parameter"):
        result["name"] = props.get("Name", "")
        result["value"] = props.get("Value", "")
        result["type"] = props.get("Type", "String")

    elif rtype in ("AWS::Kinesis::Stream", "AWS::Kinesis::Stream"):
        result["name"] = props.get("Name", "")
        if "ShardCount" in props:
            result["shards"] = int(props["ShardCount"])

    elif rtype in ("AWS::Lambda::Function", "AWS::Serverless::Function"):
        result["name"] = props.get("FunctionName", "")
        result["code"] = props.get("CodeUri", props.get("Code", {}).get("S3Bucket", "") + "/" + props.get("Code", {}).get("S3Key", ""))
        result["handler"] = props.get("Handler", "")
        result["runtime"] = props.get("Runtime", "")
        if "Timeout" in props:
            result["timeout"] = int(props["Timeout"])
        if "MemorySize" in props:
            result["memory"] = int(props["MemorySize"])

    elif rtype in ("AWS::StepFunctions::StateMachine", "AWS::StepFunctions::StateMachine"):
        result["name"] = props.get("StateMachineName", "")
        result["definition"] = props.get("DefinitionString", props.get("Definition", "{}"))

    elif rtype in ("AWS::Events::Rule", "AWS::Events::Rule"):
        result["name"] = props.get("Name", "")
        if "ScheduleExpression" in props:
            result["schedule"] = props["ScheduleExpression"]
        if "EventPattern" in props:
            result["pattern"] = props["EventPattern"]

    elif rtype in ("AWS::CloudWatch::Alarm", "AWS::CloudWatch::Alarm"):
        result["name"] = props.get("AlarmName", "")
        result["namespace"] = props.get("Namespace", "")
        result["metric"] = props.get("MetricName", "")
        if "Threshold" in props:
            result["threshold"] = float(props["Threshold"])

    return result


def parse(path: Path, template_file: str | None = None, parameters: dict[str, str] | None = None) -> dict[str, list]:
    """Parse a SAM project and return seed-formatted resources."""
    template_data = load_sam_template(path, template_file, parameters)
    template = template_data["template"]
    params = template_data["parameters"]

    resources = template.get("Resources", {})
    resolved = resolve_template({"Resources": resources, "Parameters": template.get("Parameters", {})}, template_data["parameters"])
    return sam_to_seed(resolved.get("Resources", {}))