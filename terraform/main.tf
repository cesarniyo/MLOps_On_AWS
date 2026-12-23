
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
# Sagemaker Unified Studio
# -----------------------------------------------------------
# 1. Unified Studio (DataZone V2) Domain
resource "aws_datazone_domain" "unified_studio" {
  name                  = "mlops-unified-studio-v2"
  domain_version        = "V2"
  domain_execution_role = module.iam.smus_domain_role_arn
  service_role          = module.iam.smus_domain_role_arn
}

# 1b. S3 Tooling Bucket required by DataZone Blueprints
resource "aws_s3_bucket" "smus_tooling" {
  bucket        = "amazon-datazone-${data.aws_caller_identity.current.account_id}-${data.aws_region.current.region}-tooling"
  force_destroy = true
}

# 1c. Look up and Enable the Managed "Tooling" Blueprint on the Domain
data "aws_datazone_environment_blueprint" "tooling" {
  domain_id = aws_datazone_domain.unified_studio.id
  name      = "Tooling"
  managed   = true
}

resource "aws_datazone_environment_blueprint_configuration" "tooling" {
  domain_id                = aws_datazone_domain.unified_studio.id
  environment_blueprint_id = data.aws_datazone_environment_blueprint.tooling.id
  provisioning_role_arn    = module.iam.smus_domain_role_arn
  manage_access_role_arn   = module.iam.smus_domain_role_arn
  enabled_regions          = [data.aws_region.current.region]

  regional_parameters = {
    (data.aws_region.current.region) = {
      S3Location = "s3://${aws_s3_bucket.smus_tooling.bucket}"
      VpcId      = module.network.vpc_id
      Subnets    = join(",", module.network.subnet_id_private)
    }
  }
}

# 1d. Grant permission for projects to create environments from the Tooling blueprint
resource "awscc_datazone_policy_grant" "tooling_blueprint_grant" {
  domain_identifier = aws_datazone_domain.unified_studio.id
  entity_identifier = "${data.aws_caller_identity.current.account_id}:${data.aws_datazone_environment_blueprint.tooling.id}"
  entity_type       = "ENVIRONMENT_BLUEPRINT_CONFIGURATION"
  policy_type       = "CREATE_ENVIRONMENT_FROM_BLUEPRINT"

  detail = {
    create_environment_from_blueprint = jsonencode({})
  }

  principal = {
    project = {
      project_designation = "CONTRIBUTOR"
      project_grant_filter = {
        domain_unit_filter = {
          domain_unit                = aws_datazone_domain.unified_studio.root_domain_unit_id
          include_child_domain_units = true
        }
      }
    }
  }

  depends_on = [
    aws_datazone_environment_blueprint_configuration.tooling
  ]
}

# 2. Unified Studio Project Profile (Wired to Tooling Blueprint for Default IAM Connection)
resource "awscc_datazone_project_profile" "ml_profile" {
  domain_identifier = aws_datazone_domain.unified_studio.id
  name              = "mlops-project-profile"
  description       = "Default profile for ML training and inference projects"
  status            = "ENABLED"

  environment_configurations = [
    {
      name                     = "Tooling"
      environment_blueprint_id = data.aws_datazone_environment_blueprint.tooling.id
      deployment_mode          = "ON_CREATE"
      deployment_order         = 0
      aws_account = {
        aws_account_id = data.aws_caller_identity.current.account_id
      }
      aws_region = {
        region_name = data.aws_region.current.region
      }
    }
  ]

  depends_on = [
    aws_datazone_environment_blueprint_configuration.tooling
  ]
}

removed {
  from = awscc_datazone_project.ml_project_v2
  lifecycle { destroy = false }
}



# 3. Unified Studio Project
resource "awscc_datazone_project" "ml_project_v4" {
  domain_identifier  = aws_datazone_domain.unified_studio.id
  name               = "ml-training-inference-project-v4"
  description        = "Project for ML training, batch inference, and real-time endpoints"
  project_profile_id = awscc_datazone_project_profile.ml_profile.project_profile_id

  depends_on = [
    awscc_datazone_policy_grant.tooling_blueprint_grant
  ]
}

# 3b. Register your IAM user in the Unified Studio Domain
resource "awscc_datazone_user_profile" "admin_user" {
  domain_identifier = aws_datazone_domain.unified_studio.id
  user_identifier   = "arn:aws:iam::927765266034:user/automation-user"
  user_type         = "IAM_USER"
  status            = "ACTIVATED"
}

# 3c. Add yourself as PROJECT_OWNER so the project appears in the UI
resource "awscc_datazone_project_membership" "admin_membership" {
  domain_identifier  = aws_datazone_domain.unified_studio.id
  project_identifier = awscc_datazone_project.ml_project_v3.project_id
  designation        = "PROJECT_OWNER"

  member = {
    user_identifier = awscc_datazone_user_profile.admin_user.user_profile_id
  }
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




#========================================================================================================

# # MAINTAINER Cesar NIYO "email@gmail.com"

# data "aws_region" "current" {}

# # -----------------------------------------------------------
# # Role Creation
# # -----------------------------------------------------------
# module "iam" {
#   source      = "./modules/iam"
#   name_prefix = local.name_prefix
# }

# # -----------------------------------------------------------
# # Network
# # -----------------------------------------------------------
# module "network" {
#   source                    = "./modules/network"
#   my_home_ip_cidr           = var.my_home_ip_cidr
#   bastion_public_key_string = var.bastion_public_key_string
# }

# # -----------------------------------------------------------
# # Step 1: Forget manually deleted DataZone resources from state
# # -----------------------------------------------------------
# removed {
#   from = aws_datazone_domain.unified_studio
#   lifecycle { destroy = false }
# }
# removed {
#   from = aws_datazone_environment_blueprint_configuration.tooling
#   lifecycle { destroy = false }
# }
# removed {
#   from = awscc_datazone_project_profile.ml_profile
#   lifecycle { destroy = false }
# }
# removed {
#   from = awscc_datazone_project.ml_project_v2
#   lifecycle { destroy = false }
# }
# removed {
#   from = awscc_datazone_user_profile.admin_user
#   lifecycle { destroy = false }
# }
# removed {
#   from = awscc_datazone_user_profile.cicd_role_user
#   lifecycle { destroy = false }
# }
# removed {
#   from = awscc_datazone_project_membership.admin_membership
#   lifecycle { destroy = false }
# }
# removed {
#   from = awscc_datazone_policy_grant.tooling_blueprint_grant
#   lifecycle { destroy = false }
# }

# # S3 Tooling Bucket
# resource "aws_s3_bucket" "smus_tooling" {
#   bucket        = "amazon-datazone-${data.aws_caller_identity.current.account_id}-${data.aws_region.current.region}-tooling"
#   force_destroy = true
# }

# # 4. Underlying SageMaker Domain with 1-Hour (60 min) Idle Shutdown
# resource "aws_sagemaker_domain" "compute_domain" {
#   domain_name = "smus-compute-domain"
#   auth_mode   = "IAM"
#   vpc_id      = module.network.vpc_id
#   subnet_ids  = module.network.subnet_id_private

#   default_user_settings {
#     execution_role = module.iam.sagemaker_exec_role_arn

#     jupyter_lab_app_settings {
#       app_lifecycle_management {
#         idle_settings {
#           lifecycle_management        = "ENABLED"
#           idle_timeout_in_minutes     = 60
#           min_idle_timeout_in_minutes = 60
#           max_idle_timeout_in_minutes = 60
#         }
#       }
#     }

#     code_editor_app_settings {
#       app_lifecycle_management {
#         idle_settings {
#           lifecycle_management        = "ENABLED"
#           idle_timeout_in_minutes     = 60
#           min_idle_timeout_in_minutes = 60
#           max_idle_timeout_in_minutes = 60
#         }
#       }
#     }
#   }
# }
