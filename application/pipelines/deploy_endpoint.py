import argparse
import boto3
from botocore.exceptions import ClientError
from sagemaker.core.helper.session_helper import Session
from sagemaker.serve.model_builder import ModelBuilder


def get_latest_approved_model_arn(sm_client, model_package_group: str) -> str:
    response = sm_client.list_model_packages(
        ModelPackageGroupName=model_package_group,
        ModelApprovalStatus="Approved",
        SortBy="CreationTime",
        SortOrder="Descending",
        MaxResults=1,
    )
    packages = response.get("ModelPackageSummaryList", [])
    if not packages:
        raise RuntimeError(f"No Approved model packages found in group '{model_package_group}'.")
    return packages[0]["ModelPackageArn"]


def endpoint_exists(sm_client, endpoint_name: str) -> bool:
    try:
        sm_client.describe_endpoint(EndpointName=endpoint_name)
        return True
    except ClientError as e:
        if "Could not find endpoint" in str(e):
            return False
        raise


def deploy_or_update_endpoint(
    region: str,
    role_arn: str,
    bucket: str,
    model_package_group: str,
    endpoint_name: str,
    instance_type: str,
    instance_count: int,
    tags: list,
):
    boto_session = boto3.Session(region_name=region)
    sm_client = boto_session.client("sagemaker")
    sm_session = Session(boto_session=boto_session, default_bucket=bucket)

    model_package_arn = get_latest_approved_model_arn(sm_client, model_package_group)
    print(f"Deploying approved model package: {model_package_arn}")

    model_builder = ModelBuilder(
        model_package_arn=model_package_arn,
        role_arn=role_arn,
        sagemaker_session=sm_session,
    )

    exists = endpoint_exists(sm_client, endpoint_name)
    print(f"Endpoint '{endpoint_name}' exists={exists}. Starting deployment...")

    model_builder.deploy(
        endpoint_name=endpoint_name,
        initial_instance_count=instance_count,
        instance_type=instance_type,
        update_endpoint=exists,
        tags=tags if tags else None,
    )
    print(f"Endpoint '{endpoint_name}' is InService.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="us-east-2")
    parser.add_argument("--role-arn", required=True)
    parser.add_argument("--bucket", default="cesar5000")
    parser.add_argument("--model-group", default="mlops-prod-models")
    parser.add_argument("--endpoint-name", default="mlops-realtime-endpoint")
    parser.add_argument("--instance-type", default="ml.m5.large")
    parser.add_argument("--instance-count", type=int, default=1)
    parser.add_argument("--domain-id", default="")
    parser.add_argument("--project-id", default="")
    args = parser.parse_args()

    tags = []
    if args.domain_id and args.project_id:
        tags = [
            {"Key": "AmazonDataZoneDomain", "Value": args.domain_id},
            {"Key": "AmazonDataZoneProject", "Value": args.project_id},
        ]

    deploy_or_update_endpoint(
        region=args.region,
        role_arn=args.role_arn,
        bucket=args.bucket,
        model_package_group=args.model_group,
        endpoint_name=args.endpoint_name,
        instance_type=args.instance_type,
        instance_count=args.instance_count,
        tags=tags,
    )
