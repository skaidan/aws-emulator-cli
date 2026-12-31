"""CDK parser: extracts resources from cdk.out or cdk synth for seed generation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .. import seed as seedlib

# Map CDK (CloudFormation) resource types to seed sections
CDK_TO_SEED = {
    # Core services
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


def run_cdk_synth(path: Path, app_command: str | None = None, cdk_out: Path | None = None) -> dict[str, Any]:
    """Run cdk synth or use existing cdk.out to get CloudFormation template."""
    if cdk_out and cdk_out.exists():
        # Use existing cdk.out
        stack_files = list(cdk_out.glob("*.template.json"))
        if not stack_files:
            return {}
        # Merge all stacks
        merged = {"Resources": {}, "Parameters": {}, "Outputs": {}}
        for stack_file in stack_files:
            data = json.loads(stack_file.read_text(encoding="utf-8"))
            merged["Resources"].update(data.get("Resources", {}))
            merged["Parameters"].update(data.get("Parameters", {}))
            merged["Outputs"].update(data.get("Outputs", {}))
        return merged

    # Run cdk synth
    cmd = ["cdk", "synth", "--no-staging", "--output", str(cdk_out or Path.cwd() / "cdk.out")]
    if app_command:
        cmd = app_command.split() + ["synth", "--no-staging", "--output", str(cdk_out or Path.cwd() / "cdk.out")]
    else:
        cmd = ["cdk", "synth", "--no-staging", "--output", str(cdk_out or Path.cwd() / "cdk.out")]

    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(Path.cwd()))
    if result.returncode != 0:
        raise RuntimeError(f"cdk synth failed: {result.stderr}")

    # Find the output directory
    out_dir = cdk_out or Path.cwd() / "cdk.out"
    return run_cdk_synth(Path("."), cdk_out=out_dir)


def parse_cdk_template(template: dict[str, Any], stacks: list[str] | None = None) -> dict[str, list]:
    """Parse CloudFormation template and extract resources for seed generation."""
    resources = template.get("Resources", {})
    result = {}

    for logical_id, resource in resources.items():
        rtype = resource.get("Type")
        if resource.get("Condition"):
            # Could evaluate condition
            pass

        if resource.get("Metadata", {}).get("aws:cdk:path"):
            # Extract stack name from path
            path = resource["Metadata"]["aws:cdk:path"]
            stack_name = path.split("/")[1] if "/" in path else "default"

        if rtype in CDK_TO_SEED:
            section = CDK_TO_SEED[rtype]
            if section not in result:
                result[section] = []

            # Map properties to seed format
            entry = map_cdk_properties(resource)
            entry["name"] = resource.get("Properties", {}).get("Name") or resource.get("LogicalId", "")
            if section not in result:
                result[section] = []
            result[section].append(entry)

    return result


def map_cdk_properties(resource: dict[str, Any]) -> dict[str, Any]:
    """Map CloudFormation properties to seed fields."""
    props = resource.get("Properties", {})
    result = {}

    # Common properties
    for key in ["Name", "Name", "BucketName", "QueueName", "TableName", "TopicName",
                "SecretName", "Name", "StreamName", "FunctionName", "DeliveryStreamName",
                "StateMachineName", "Name", "AlarmName", "DBClusterIdentifier",
                "DBInstanceIdentifier", "CacheClusterId", "ReplicationGroupId",
                "VpcId", "CidrBlock", "GroupName", "Name", "Name", "Name",
                "TargetGroupName", "AutoScalingGroupName", "ApplicationName",
                "EnvironmentName", "DistributionConfig", "Name", "Name",
                "ResolverEndpointType", "DomainName", "Name", "Name", "Name",
                "Name", "Name", "Name", "Name", "Name", "Name", "Name", "Name",
                "Name", "Name", "Name", "Name", "Name", "Name", "Name", "Name",
                "Name", "Name", "Name", "Name", "Name", "Name", "Name", "Name"]:
        if key in props:
            result[key.lower()] = props[key]

    # Type-specific mappings
    return result


def cdk_to_seed(resources: dict[str, Any]) -> dict[str, list]:
    """Convert parsed CDK resources to seed format."""
    result = {}
    for rtype, instances in resources.items():
        section = CDK_TO_SEED.get(rtype)
        if not section:
            continue
        if section not in result:
            result[section] = []
        for name, attrs in instances.items():
            entry = {"name": name}
            entry.update(map_cdk_properties(attrs))
            result[section].append(entry)
    return result


def parse(path: Path, app_command: str | None = None, stacks: list[str] | None = None, cdk_out: Path | None = None) -> dict[str, list]:
    """Parse a CDK project and return seed-formatted resources."""
    template = run_cdk_synth(path, app_command, cdk_out)
    return parse_cdk_template(template, stacks)