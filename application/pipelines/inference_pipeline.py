import os
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-2")

import argparse
import time
import boto3
from sagemaker.core.transformer import Transformer
from sagemaker.core.workflow.parameters import ParameterInteger, ParameterString
from sagemaker.core.workflow.pipeline_context import PipelineSession
from sagemaker.mlops.workflow.pipeline import Pipeline
from sagemaker.mlops.workflow.steps import TransformStep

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

def create_sagemaker_model(sm_client, role_arn: str, model_package_arn: str, tags: list) -> str:
    model_name = f"mlops-batch-model-{int(time.time())}"
    sm_client.create_model(
        ModelName=model_name,
        PrimaryContainer={"ModelPackageName": model_package_arn},
        ExecutionRoleArn=role_arn,
        Tags=tags,
    )
    print(f"Created SageMaker Model '{model_name}' from {model_package_arn}")
    return model_name

def get_inference_pipeline(
    region: str,
    bucket: str,
    model_name: str,
) -> Pipeline:
    boto_session = boto3.Session(region_name=region)
    pipeline_session = PipelineSession(boto_session=boto_session, default_bucket=bucket)

    batch_input_uri = ParameterString(
        name="BatchInputUri",
        default_value=f"s3://{bucket}/data/batch-input/",
    )
    batch_output_uri = ParameterString(
        name="BatchOutputUri",
        default_value=f"s3://{bucket}/data/batch-output/",
    )
    transform_instance_type = ParameterString(
        name="TransformInstanceType",
        default_value="ml.m5.large",
    )
    transform_instance_count = ParameterInteger(
        name="TransformInstanceCount",
        default_value=1,
    )

    transformer = Transformer(
        model_name=model_name,
        instance_type=transform_instance_type,
        instance_count=transform_instance_count,
        output_path=batch_output_uri,
        accept="text/csv",
        assemble_with="Line",
        sagemaker_session=pipeline_session,
    )

    step_transform = TransformStep(
        name="RunBatchInference",
        step_args=transformer.transform(
            data=batch_input_uri,
            content_type="text/csv",
            split_type="Line",
        ),
    )

    return Pipeline(
        name="mlops-batch-inference-pipeline",
        parameters=[
            batch_input_uri,
            batch_output_uri,
            transform_instance_type,
            transform_instance_count,
        ],
        steps=[step_transform],
        sagemaker_session=pipeline_session,
    )

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="us-east-2")
    parser.add_argument("--role-arn", required=True)
    parser.add_argument("--bucket", default="cesar5000")
    parser.add_argument("--model-group", default="mlops-model-package-group")
    parser.add_argument("--execute", default="false")
    parser.add_argument("--domain-id", default="")
    parser.add_argument("--project-id", default="")
    args = parser.parse_args()

    tags = []
    if args.domain_id and args.project_id:
        tags = [
            {"Key": "AmazonDataZoneDomain", "Value": args.domain_id},
            {"Key": "AmazonDataZoneProject", "Value": args.project_id},
        ]

    sm_client = boto3.client("sagemaker", region_name=args.region)
    model_arn = get_latest_approved_model_arn(sm_client, args.model_group)
    model_name = create_sagemaker_model(sm_client, args.role_arn, model_arn, tags)

    pipeline = get_inference_pipeline(args.region, args.bucket, model_name)
    pipeline.upsert(role_arn=args.role_arn, tags=tags if tags else None)
    print("Upserted mlops-batch-inference-pipeline.")

    if args.execute.lower() == "true":
        execution = pipeline.start()
        print(f"Started batch inference execution: {execution.arn}")
