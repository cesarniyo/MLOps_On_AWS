# MAINTAINER Cesar NIYO "email@gmail.com"

data "aws_region" "current" {}

# -----------------------------------------------------------
# Role Creation
# -----------------------------------------------------------
module "iam" {
  source      = "./modules/iam"
  name_prefix = local.name_prefix
}

# -----------------------------------------------------------
# Network
# -----------------------------------------------------------
module "network" {
  source                    = "./modules/network"
  my_home_ip_cidr           = var.my_home_ip_cidr
  bastion_public_key_string = var.bastion_public_key_string
}

# -----------------------------------------------------------
# Step 1: Forget manually deleted DataZone resources from state
# -----------------------------------------------------------
removed {
  from = aws_datazone_domain.unified_studio
  lifecycle { destroy = false }
}
removed {
  from = aws_datazone_environment_blueprint_configuration.tooling
  lifecycle { destroy = false }
}
removed {
  from = awscc_datazone_project_profile.ml_profile
  lifecycle { destroy = false }
}
removed {
  from = awscc_datazone_project.ml_project_v2
  lifecycle { destroy = false }
}
removed {
  from = awscc_datazone_user_profile.admin_user
  lifecycle { destroy = false }
}
removed {
  from = awscc_datazone_user_profile.cicd_role_user
  lifecycle { destroy = false }
}
removed {
  from = awscc_datazone_project_membership.admin_membership
  lifecycle { destroy = false }
}
removed {
  from = awscc_datazone_policy_grant.tooling_blueprint_grant
  lifecycle { destroy = false }
}

# S3 Tooling Bucket
resource "aws_s3_bucket" "smus_tooling" {
  bucket        = "amazon-datazone-${data.aws_caller_identity.current.account_id}-${data.aws_region.current.region}-tooling"
  force_destroy = true
}

# 4. Underlying SageMaker Domain with 1-Hour (60 min) Idle Shutdown
resource "aws_sagemaker_domain" "compute_domain" {
  domain_name = "smus-compute-domain"
  auth_mode   = "IAM"
  vpc_id      = module.network.vpc_id
  subnet_ids  = module.network.subnet_id_private

  default_user_settings {
    execution_role = module.iam.sagemaker_exec_role_arn

    jupyter_lab_app_settings {
      app_lifecycle_management {
        idle_settings {
          lifecycle_management        = "ENABLED"
          idle_timeout_in_minutes     = 60
          min_idle_timeout_in_minutes = 60
          max_idle_timeout_in_minutes = 60
        }
      }
    }

    code_editor_app_settings {
      app_lifecycle_management {
        idle_settings {
          lifecycle_management        = "ENABLED"
          idle_timeout_in_minutes     = 60
          min_idle_timeout_in_minutes = 60
          max_idle_timeout_in_minutes = 60
        }
      }
    }
  }
}
