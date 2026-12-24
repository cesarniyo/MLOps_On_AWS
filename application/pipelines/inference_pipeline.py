import os
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-2")

import argparse
import boto3
from sagemaker.core.resources import Model
from sagemaker.core.transformer import Transformer
from sagemaker.core.workflow.parameters import ParameterInteger, ParameterString
from sagemaker.core.workflow.pipeline_context import PipelineSession
from sagemaker.mlops.workflow.model_step import ModelStep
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

def get_inference_pipeline(
    region: str,
    role_arn: str,
    bucket: str,
    model_package_arn: str,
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

    # Step 1: Create SageMaker Model from Approved Model Registry Package (SDK v3)
    step_create_model = ModelStep(
        name="CreateInferenceModel",
        step_args=Model.create(
            model_name="mlops-batch-inference-model",
            primary_container={"model_package_name": model_package_arn},
            execution_role_arn=role_arn,
            sagemaker_session=pipeline_session,
        ),
    )

    # Step 2: Run Batch Transform Scoring
    transformer = Transformer(
        model_name=step_create_model.properties.ModelName,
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
        steps=[step_create_model, step_transform],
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

    sm_client = boto3.client("sagemaker", region_name=args.region)
    model_arn = get_latest_approved_model_arn(sm_client, args.model_group)

    tags = []
    if args.domain_id and args.project_id:
        tags = [
            {"Key": "AmazonDataZoneDomain", "Value": args.domain_id},
            {"Key": "AmazonDataZoneProject", "Value": args.project_id},
        ]

    pipeline = get_inference_pipeline(args.region, args.role_arn, args.bucket, model_arn)
    pipeline.upsert(role_arn=args.role_arn, tags=tags if tags else None)
    print("Upserted mlops-batch-inference-pipeline.")

    if args.execute.lower() == "true":
        execution = pipeline.start()
        print(f"Started batch inference execution: {execution.arn}")
