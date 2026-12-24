import os
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-2")

import argparse
import boto3
from sagemaker.core import image_uris
from sagemaker.core.processing import ScriptProcessor
from sagemaker.core.shapes import (
    ProcessingInput,
    ProcessingOutput,
    ProcessingS3Input,
    ProcessingS3Output,
)
from sagemaker.core.workflow.parameters import ParameterString
from sagemaker.core.workflow.pipeline_context import PipelineSession
from sagemaker.mlops.workflow.pipeline import Pipeline
from sagemaker.mlops.workflow.steps import ProcessingStep

BASE_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
BATCH_INFER_SCRIPT = os.path.join(BASE_DIR, "src", "batch_infer.py")

def get_latest_approved_model_s3_uri(sm_client, model_package_group: str) -> str:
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

    pkg_arn = packages[0]["ModelPackageArn"]
    pkg_details = sm_client.describe_model_package(ModelPackageName=pkg_arn)
    model_s3_uri = pkg_details["InferenceSpecification"]["Containers"][0]["ModelDataUrl"]
    print(f"Resolved latest approved model artifact: {model_s3_uri}")
    return model_s3_uri

def get_inference_pipeline(
    region: str,
    role_arn: str,
    bucket: str,
    model_data_uri: str,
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

    xgb_image_uri = image_uris.retrieve(
        framework="xgboost",
        region=region,
        version="1.7-1",
    )

    processor = ScriptProcessor(
        image_uri=xgb_image_uri,
        command=["python3"],
        instance_type="ml.t3.medium",
        instance_count=1,
        base_job_name="mlops-batch-infer",
        role=role_arn,
        sagemaker_session=pipeline_session,
    )

    step_batch_infer = ProcessingStep(
        name="RunBatchInference",
        step_args=processor.run(
            code=BATCH_INFER_SCRIPT,
            inputs=[
                ProcessingInput(
                    input_name="model-artifact",
                    s3_input=ProcessingS3Input(
                        s3_uri=model_data_uri,
                        local_path="/opt/ml/processing/model",
                        s3_data_type="S3Prefix",
                        s3_input_mode="File",
                    ),
                ),
                ProcessingInput(
                    input_name="batch-data",
                    s3_input=ProcessingS3Input(
                        s3_uri=batch_input_uri,
                        local_path="/opt/ml/processing/input",
                        s3_data_type="S3Prefix",
                        s3_input_mode="File",
                    ),
                ),
            ],
            outputs=[
                ProcessingOutput(
                    output_name="predictions",
                    s3_output=ProcessingS3Output(
                        s3_uri=batch_output_uri,
                        local_path="/opt/ml/processing/output",
                        s3_upload_mode="EndOfJob",
                    ),
                )
            ],
        ),
    )

    return Pipeline(
        name="mlops-batch-inference-pipeline",
        parameters=[batch_input_uri, batch_output_uri],
        steps=[step_batch_infer],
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
    model_s3_uri = get_latest_approved_model_s3_uri(sm_client, args.model_group)

    pipeline = get_inference_pipeline(args.region, args.role_arn, args.bucket, model_s3_uri)
    pipeline.upsert(role_arn=args.role_arn, tags=tags if tags else None)
    print("Upserted mlops-batch-inference-pipeline.")

    if args.execute.lower() == "true":
        execution = pipeline.start()
        print(f"Started batch inference execution: {execution.arn}")
