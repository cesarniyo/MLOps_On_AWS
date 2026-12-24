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
from sagemaker.core.workflow.functions import Join
from sagemaker.core.workflow.parameters import ParameterInteger, ParameterString
from sagemaker.core.workflow.pipeline_context import PipelineSession
from sagemaker.mlops.workflow.model_step import ModelStep
from sagemaker.mlops.workflow.pipeline import Pipeline
from sagemaker.mlops.workflow.steps import ProcessingStep
from sagemaker.serve.model_builder import ModelBuilder



BASE_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
PREPROCESS_SCRIPT = os.path.join(BASE_DIR, "src", "preprocess.py")
TRAIN_SCRIPT = os.path.join(BASE_DIR, "src", "train.py")


def get_pipeline(region: str, role_arn: str, bucket: str, model_package_group: str) -> Pipeline:
    boto_session = boto3.Session(region_name=region)
    pipeline_session = PipelineSession(boto_session=boto_session, default_bucket=bucket)

    input_data_uri = ParameterString(
        name="InputDataUri",
        default_value=f"s3://{bucket}/data/abalone.csv",
    )
    instance_count = ParameterInteger(name="TrainingInstanceCount", default_value=1)
    training_instance_type = ParameterString(
        name="TrainingInstanceType", default_value="ml.t3.medium",  # "ml.m4.xlarge", "ml.m5.large"
    )

    # Step 1: Data Preprocessing
    sklearn_image_uri = image_uris.retrieve(
        framework="sklearn",
        region=region,
        version="1.2-1",
    )

    processor = ScriptProcessor(
        image_uri=sklearn_image_uri,
        command=["python3"],
        instance_type="ml.t3.medium",  # "ml.m5.large",
        instance_count=1,
        base_job_name="mlops-preprocess",
        role=role_arn,
        sagemaker_session=pipeline_session,
    )

    step_process = ProcessingStep(
        name="PreprocessData",
        step_args=processor.run(
            code=PREPROCESS_SCRIPT,
            inputs=[
                ProcessingInput(
                    input_name="raw-data",
                    s3_input=ProcessingS3Input(
                        s3_uri=input_data_uri,
                        local_path="/opt/ml/processing/input",
                        s3_data_type="S3Prefix",
                        s3_input_mode="File",
                    ),
                )
            ],
            outputs=[
                ProcessingOutput(
                    output_name="train",
                    s3_output=ProcessingS3Output(
                        s3_uri=f"s3://{bucket}/data/processed/train",
                        local_path="/opt/ml/processing/train",
                        s3_upload_mode="EndOfJob",
                    ),
                ),
                ProcessingOutput(
                    output_name="validation",
                    s3_output=ProcessingS3Output(
                        s3_uri=f"s3://{bucket}/data/processed/validation",
                        local_path="/opt/ml/processing/validation",
                        s3_upload_mode="EndOfJob",
                    ),
                ),
            ],
        ),
    )

    # Step 2: Model Training (XGBoost via ScriptProcessor on ml.t3.medium)
    xgb_image_uri = image_uris.retrieve(
        framework="xgboost",
        region=region,
        version="1.7-1",
    )

    train_processor = ScriptProcessor(
        image_uri=xgb_image_uri,
        command=["python3"],
        instance_type=training_instance_type,
        instance_count=instance_count,
        base_job_name="mlops-train",
        role=role_arn,
        sagemaker_session=pipeline_session,
    )

    step_train = ProcessingStep(
        name="TrainModel",
        step_args=train_processor.run(
            code=TRAIN_SCRIPT,
            inputs=[
                ProcessingInput(
                    input_name="train",
                    s3_input=ProcessingS3Input(
                        s3_uri=step_process.properties.ProcessingOutputConfig.Outputs[
                            "train"
                        ].S3Output.S3Uri,
                        local_path="/opt/ml/processing/train",
                        s3_data_type="S3Prefix",
                        s3_input_mode="File",
                    ),
                ),
                ProcessingInput(
                    input_name="validation",
                    s3_input=ProcessingS3Input(
                        s3_uri=step_process.properties.ProcessingOutputConfig.Outputs[
                            "validation"
                        ].S3Output.S3Uri,
                        local_path="/opt/ml/processing/validation",
                        s3_data_type="S3Prefix",
                        s3_input_mode="File",
                    ),
                ),
            ],
            outputs=[
                ProcessingOutput(
                    output_name="model",
                    s3_output=ProcessingS3Output(
                        s3_uri=f"s3://{bucket}/models/artifacts",
                        local_path="/opt/ml/processing/model",
                        s3_upload_mode="EndOfJob",
                    ),
                )
            ],
        ),
    )

    # Step 3: Register Model in SageMaker Model Registry
    model_artifact_uri = Join(
        on="/",
        values=[
            step_train.properties.ProcessingOutputConfig.Outputs["model"].S3Output.S3Uri,
            "model.tar.gz",
        ],
    )

    model_builder = ModelBuilder(
        image_uri=xgb_image_uri,
        s3_model_data_url=model_artifact_uri,
        role_arn=role_arn,
        sagemaker_session=pipeline_session,
    )

    step_register = ModelStep(
        name="RegisterTrainedModel",
        step_args=model_builder.register(
            content_types=["text/csv"],
            response_types=["text/csv"],
            inference_instances=["ml.t2.medium", "ml.m5.large"],
            transform_instances=["ml.m5.large"],
            model_package_group_name=model_package_group,
            approval_status="Approved",
        ),
    )

    return Pipeline(
        name="mlops-training-pipeline",
        parameters=[input_data_uri, instance_count, training_instance_type],
        steps=[step_process, step_train, step_register],
        sagemaker_session=pipeline_session,
    )



# if __name__ == "__main__":
#     parser = argparse.ArgumentParser()
#     parser.add_argument("--region", default="us-east-2")
#     parser.add_argument("--role-arn", required=True)
#     parser.add_argument("--bucket", default="cesar5000")
#     parser.add_argument("--model-group", default="mlops-prod-models")
#     parser.add_argument("--domain-id", default="")
#     parser.add_argument("--project-id", default="")
#     parser.add_argument("--wait", action="store_true")
#     args = parser.parse_args()

#     tags = []
#     if args.domain_id and args.project_id:
#         tags = [
#             {"Key": "AmazonDataZoneDomain", "Value": args.domain_id},
#             {"Key": "AmazonDataZoneProject", "Value": args.project_id},
#         ]

#     pipeline = get_pipeline(args.region, args.role_arn, args.bucket, args.model_group)
#     pipeline.upsert(role_arn=args.role_arn, tags=tags if tags else None)
#     execution = pipeline.start()
#     print(f"Started training pipeline execution: {execution.arn}")

#     if args.wait:
#         try:
#             execution.wait()
#             print("Training pipeline execution completed.")
#         except Exception as e:
#             print(f"\nPipeline execution failed: {e}\n--- Step Details ---")
#             for step in execution.list_steps():
#                 if step.get("StepStatus") == "Failed":
#                     print(f"Failed Step: {step.get('StepName')}")
#                     print(f"Failure Reason: {step.get('FailureReason')}")
#             raise


def ensure_model_package_group(region: str, group_name: str, tags: list):
    sm_client = boto3.client("sagemaker", region_name=region)
    try:
        resp = sm_client.describe_model_package_group(ModelPackageGroupName=group_name)
        group_arn = resp["ModelPackageGroupArn"]
    except sm_client.exceptions.ClientError:
        sm_client.create_model_package_group(
            ModelPackageGroupName=group_name,
            ModelPackageGroupDescription="Models registered by MLOps CI/CD pipeline",
            Tags=tags if tags else [],
        )
        print(f"Created and tagged model package group: {group_name}")
        return

    if tags:
        sm_client.add_tags(ResourceArn=group_arn, Tags=tags)
        print(f"Updated DataZone project tags on model package group: {group_name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="us-east-2")
    parser.add_argument("--role-arn", required=True)
    parser.add_argument("--bucket", default="cesar5000")
    parser.add_argument("--model-group", default="cesar-model-package-group")
    parser.add_argument("--domain-id", default="")
    parser.add_argument("--project-id", default="")
    parser.add_argument("--wait", action="store_true")
    args = parser.parse_args()

    tags = []
    if args.domain_id and args.project_id:
        tags = [
            {"Key": "AmazonDataZoneDomain", "Value": args.domain_id},
            {"Key": "AmazonDataZoneProject", "Value": args.project_id},
        ]

    ensure_model_package_group(args.region, args.model_group, tags)
    pipeline = get_pipeline(args.region, args.role_arn, args.bucket, args.model_group)
    pipeline.upsert(role_arn=args.role_arn, tags=tags if tags else None)
    execution = pipeline.start()
    print(f"Started training pipeline execution: {execution.arn}")

    if args.wait:
        try:
            execution.wait()
            print("Training pipeline execution completed.")
        except Exception as e:
            print(f"\nPipeline execution failed: {e}\n--- Step Details ---")
            for step in execution.list_steps():
                if step.get("StepStatus") == "Failed":
                    print(f"Failed Step: {step.get('StepName')}")
                    print(f"Failure Reason: {step.get('FailureReason')}")
            raise
