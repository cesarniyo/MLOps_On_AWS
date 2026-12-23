import os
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
from sagemaker.core.workflow.parameters import ParameterInteger, ParameterString
from sagemaker.core.workflow.pipeline_context import PipelineSession
from sagemaker.mlops.workflow.model_step import ModelStep
from sagemaker.mlops.workflow.pipeline import Pipeline
from sagemaker.mlops.workflow.steps import ProcessingStep, TrainingStep
from sagemaker.serve.model_builder import ModelBuilder
from sagemaker.train import ModelTrainer
from sagemaker.train.configs import Compute, InputData, OutputDataConfig


BASE_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
PREPROCESS_SCRIPT = os.path.join(BASE_DIR, "src", "preprocess.py")



def get_pipeline(region: str, role_arn: str, bucket: str, model_package_group: str) -> Pipeline:
    boto_session = boto3.Session(region_name=region)
    pipeline_session = PipelineSession(boto_session=boto_session, default_bucket=bucket)

    input_data_uri = ParameterString(
        name="InputDataUri",
        default_value=f"s3://{bucket}/data/abalone.csv",
    )
    instance_count = ParameterInteger(name="TrainingInstanceCount", default_value=1)
    training_instance_type = ParameterString(
        name="TrainingInstanceType", default_value="ml.t3.medium", #"ml.m5.large",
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
        instance_type="ml.t3.medium", #"ml.m5.large",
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

    # Step 2: Model Training (XGBoost)
    xgb_image_uri = image_uris.retrieve(
        framework="xgboost",
        region=region,
        version="1.7-1",
    )

    trainer = ModelTrainer(
        training_image=xgb_image_uri,
        compute=Compute(
            instance_type=training_instance_type,
            instance_count=instance_count,
        ),
        output_data_config=OutputDataConfig(
            s3_output_path=f"s3://{bucket}/models/artifacts"
        ),
        hyperparameters={
            "objective": "reg:squarederror",
            "num_round": 100,
            "max_depth": 5,
            "eta": 0.2,
        },
        # hyperparameters={
        #     "objective": "binary:logistic",
        #     "num_round": 100,
        #     "max_depth": 5,
        #     "eta": 0.2,
        # },

        base_job_name="mlops-train",
        role=role_arn,
        sagemaker_session=pipeline_session,
    )

    step_train = TrainingStep(
        name="TrainModel",
        step_args=trainer.train(
            input_data_config=[
                InputData(
                    channel_name="train",
                    data_source=step_process.properties.ProcessingOutputConfig.Outputs[
                        "train"
                    ].S3Output.S3Uri,
                    content_type="text/csv",
                ),
                InputData(
                    channel_name="validation",
                    data_source=step_process.properties.ProcessingOutputConfig.Outputs[
                        "validation"
                    ].S3Output.S3Uri,
                    content_type="text/csv",
                ),
            ]
        ),
    )

    # Step 3: Register Model in SageMaker Model Registry
    model_builder = ModelBuilder(
        image_uri=xgb_image_uri,
        s3_model_data_url=step_train.properties.ModelArtifacts.S3ModelArtifacts,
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="us-east-2")
    parser.add_argument("--role-arn", required=True)
    parser.add_argument("--bucket", default="cesar5000")
    parser.add_argument("--model-group", default="mlops-prod-models")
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

    pipeline = get_pipeline(args.region, args.role_arn, args.bucket, args.model_group)
    pipeline.upsert(role_arn=args.role_arn, tags=tags if tags else None)
    execution = pipeline.start()
    print(f"Started training pipeline execution: {execution.arn}")

    if args.wait:
        execution.wait()
        print("Training pipeline execution completed.")
