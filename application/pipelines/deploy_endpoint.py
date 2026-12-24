import os
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-2")

import argparse
import time
import boto3
from botocore.exceptions import ClientError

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

def wait_for_endpoint(sm_client, endpoint_name: str):
    print(f"Waiting for endpoint '{endpoint_name}' to reach InService...")
    waiter = sm_client.get_waiter("endpoint_in_service")
    waiter.wait(EndpointName=endpoint_name)
    print(f"Endpoint '{endpoint_name}' is InService.")

def deploy_realtime_endpoint(
    region: str,
    role_arn: str,
    model_package_group: str,
    endpoint_name: str = "cesar-realtime-endpoint",
    instance_type: str = "ml.t2.medium",
    instance_count: int = 1,
    tags: list | None = None,
) -> str:
    """Creates or updates a live, dedicated EC2 real-time inference endpoint."""
    sm_client = boto3.client("sagemaker", region_name=region)
    model_package_arn = get_latest_approved_model_arn(sm_client, model_package_group)
    timestamp = int(time.time())
    model_name = f"{endpoint_name}-model-{timestamp}"
    config_name = f"{endpoint_name}-config-{timestamp}"

    print(f"[Real-Time] Creating model '{model_name}' from {model_package_arn}...")
    sm_client.create_model(
        ModelName=model_name,
        PrimaryContainer={"ModelPackageName": model_package_arn},
        ExecutionRoleArn=role_arn,
        Tags=tags or [],
    )

    sm_client.create_endpoint_config(
        EndpointConfigName=config_name,
        ProductionVariants=[
            {
                "VariantName": "AllTraffic",
                "ModelName": model_name,
                "InitialInstanceCount": instance_count,
                "InstanceType": instance_type,
                "InitialVariantWeight": 1.0,
            }
        ],
        Tags=tags or [],
    )

    if endpoint_exists(sm_client, endpoint_name):
        print(f"[Real-Time] Updating existing endpoint '{endpoint_name}'...")
        sm_client.update_endpoint(
            EndpointName=endpoint_name,
            EndpointConfigName=config_name,
        )
    else:
        print(f"[Real-Time] Creating new endpoint '{endpoint_name}'...")
        sm_client.create_endpoint(
            EndpointName=endpoint_name,
            EndpointConfigName=config_name,
            Tags=tags or [],
        )

    wait_for_endpoint(sm_client, endpoint_name)
    return endpoint_name

def deploy_serverless_endpoint(
    region: str,
    role_arn: str,
    model_package_group: str,
    endpoint_name: str = "mlops-serverless-endpoint",
    memory_size_in_mb: int = 2048,
    max_concurrency: int = 5,
    tags: list | None = None,
) -> str:
    """Creates or updates a serverless inference endpoint ($0 when idle)."""
    sm_client = boto3.client("sagemaker", region_name=region)
    model_package_arn = get_latest_approved_model_arn(sm_client, model_package_group)
    timestamp = int(time.time())
    model_name = f"{endpoint_name}-model-{timestamp}"
    config_name = f"{endpoint_name}-config-{timestamp}"

    print(f"[Serverless] Creating model '{model_name}' from {model_package_arn}...")
    sm_client.create_model(
        ModelName=model_name,
        PrimaryContainer={"ModelPackageName": model_package_arn},
        ExecutionRoleArn=role_arn,
        Tags=tags or [],
    )

    sm_client.create_endpoint_config(
        EndpointConfigName=config_name,
        ProductionVariants=[
            {
                "VariantName": "AllTraffic",
                "ModelName": model_name,
                "ServerlessConfig": {
                    "MemorySizeInMB": memory_size_in_mb,
                    "MaxConcurrency": max_concurrency,
                },
            }
        ],
        Tags=tags or [],
    )

    if endpoint_exists(sm_client, endpoint_name):
        print(f"[Serverless] Updating existing endpoint '{endpoint_name}'...")
        sm_client.update_endpoint(
            EndpointName=endpoint_name,
            EndpointConfigName=config_name,
        )
    else:
        print(f"[Serverless] Creating new endpoint '{endpoint_name}'...")
        sm_client.create_endpoint(
            EndpointName=endpoint_name,
            EndpointConfigName=config_name,
            Tags=tags or [],
        )

    wait_for_endpoint(sm_client, endpoint_name)
    return endpoint_name

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="us-east-2")
    parser.add_argument("--role-arn", required=True)
    parser.add_argument("--bucket", default="cesar5000")
    parser.add_argument("--model-group", default="mlops-model-package-group")
    parser.add_argument("--realtime-endpoint-name", default="cesar-realtime-endpoint")
    parser.add_argument("--serverless-endpoint-name", default="mlops-serverless-endpoint")
    parser.add_argument("--instance-type", default="ml.t2.medium")
    parser.add_argument("--instance-count", type=int, default=1)
    parser.add_argument("--serverless-memory-mb", type=int, default=2048)
    parser.add_argument("--serverless-max-concurrency", type=int, default=5)
    parser.add_argument("--deploy-realtime", default="true")
    parser.add_argument("--deploy-serverless", default="true")
    parser.add_argument("--domain-id", default="")
    parser.add_argument("--project-id", default="")
    args = parser.parse_args()

    tags = []
    if args.domain_id and args.project_id:
        tags = [
            {"Key": "AmazonDataZoneDomain", "Value": args.domain_id},
            {"Key": "AmazonDataZoneProject", "Value": args.project_id},
        ]

    if args.deploy_realtime.lower() == "true":
        deploy_realtime_endpoint(
            region=args.region,
            role_arn=args.role_arn,
            model_package_group=args.model_group,
            endpoint_name=args.realtime_endpoint_name,
            instance_type=args.instance_type,
            instance_count=args.instance_count,
            tags=tags,
        )

    if args.deploy_serverless.lower() == "true":
        deploy_serverless_endpoint(
            region=args.region,
            role_arn=args.role_arn,
            model_package_group=args.model_group,
            endpoint_name=args.serverless_endpoint_name,
            memory_size_in_mb=args.serverless_memory_mb,
            max_concurrency=args.serverless_max_concurrency,
            tags=tags,
        )


#================================================================================================

# import argparse
# import boto3
# from botocore.exceptions import ClientError
# from sagemaker.core.helper.session_helper import Session
# from sagemaker.serve.model_builder import ModelBuilder


# def get_latest_approved_model_arn(sm_client, model_package_group: str) -> str:
#     response = sm_client.list_model_packages(
#         ModelPackageGroupName=model_package_group,
#         ModelApprovalStatus="Approved",
#         SortBy="CreationTime",
#         SortOrder="Descending",
#         MaxResults=1,
#     )
#     packages = response.get("ModelPackageSummaryList", [])
#     if not packages:
#         raise RuntimeError(f"No Approved model packages found in group '{model_package_group}'.")
#     return packages[0]["ModelPackageArn"]


# def endpoint_exists(sm_client, endpoint_name: str) -> bool:
#     try:
#         sm_client.describe_endpoint(EndpointName=endpoint_name)
#         return True
#     except ClientError as e:
#         if "Could not find endpoint" in str(e):
#             return False
#         raise


# def deploy_or_update_endpoint(
#     region: str,
#     role_arn: str,
#     bucket: str,
#     model_package_group: str,
#     endpoint_name: str,
#     instance_type: str,
#     instance_count: int,
#     tags: list,
# ):
#     boto_session = boto3.Session(region_name=region)
#     sm_client = boto_session.client("sagemaker")
#     sm_session = Session(boto_session=boto_session, default_bucket=bucket)

#     model_package_arn = get_latest_approved_model_arn(sm_client, model_package_group)
#     print(f"Deploying approved model package: {model_package_arn}")

#     model_builder = ModelBuilder(
#         model_package_arn=model_package_arn,
#         role_arn=role_arn,
#         sagemaker_session=sm_session,
#     )

#     exists = endpoint_exists(sm_client, endpoint_name)
#     print(f"Endpoint '{endpoint_name}' exists={exists}. Starting deployment...")

#     model_builder.deploy(
#         endpoint_name=endpoint_name,
#         initial_instance_count=instance_count,
#         instance_type=instance_type,
#         update_endpoint=exists,
#         tags=tags if tags else None,
#     )
#     print(f"Endpoint '{endpoint_name}' is InService.")


# if __name__ == "__main__":
#     parser = argparse.ArgumentParser()
#     parser.add_argument("--region", default="us-east-2")
#     parser.add_argument("--role-arn", required=True)
#     parser.add_argument("--bucket", default="cesar5000")
#     parser.add_argument("--model-group", default="mlops-prod-models")
#     parser.add_argument("--endpoint-name", default="mlops-realtime-endpoint")
#     parser.add_argument("--instance-type", default="ml.m5.large")
#     parser.add_argument("--instance-count", type=int, default=1)
#     parser.add_argument("--domain-id", default="")
#     parser.add_argument("--project-id", default="")
#     args = parser.parse_args()

#     tags = []
#     if args.domain_id and args.project_id:
#         tags = [
#             {"Key": "AmazonDataZoneDomain", "Value": args.domain_id},
#             {"Key": "AmazonDataZoneProject", "Value": args.project_id},
#         ]

#     deploy_or_update_endpoint(
#         region=args.region,
#         role_arn=args.role_arn,
#         bucket=args.bucket,
#         model_package_group=args.model_group,
#         endpoint_name=args.endpoint_name,
#         instance_type=args.instance_type,
#         instance_count=args.instance_count,
#         tags=tags,
#     )
