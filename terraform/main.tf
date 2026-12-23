# MAINTAINER Cesar NIYO "email@gmail.com"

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
  name                  = "mlops-unified-studio"
  domain_version        = "V2"
  domain_execution_role = module.iam.smus_domain_role_arn
  service_role          = module.iam.smus_domain_role_arn
}

# 2. Unified Studio Project Profile
resource "awscc_datazone_project_profile" "ml_profile" {
  domain_identifier = aws_datazone_domain.unified_studio.id
  name              = "mlops-project-profile"
  description       = "Default profile for ML training and inference projects"
  status            = "ENABLED"
}

# 3. Unified Studio Project (V2 requires project_profile_id)
resource "awscc_datazone_project" "ml_project" {
  domain_identifier  = aws_datazone_domain.unified_studio.id
  name               = "ml-training-inference-project"
  description        = "Project for ML training, batch inference, and real-time endpoints"
  project_profile_id = awscc_datazone_project_profile.ml_profile.project_profile_id
}


# 3b. Register your IAM user/role in the Unified Studio Domain
resource "awscc_datazone_user_profile" "admin_user" {
  domain_identifier = aws_datazone_domain.unified_studio.id
  user_identifier   = "arn:aws:iam::927765266034:user/automation-user"# e.g., "arn:aws:iam::123456789012:user/cesar"
  user_type         = "IAM_USER"             # Use "IAM_ROLE" if you log in via an assumed role
  status            = "ACTIVATED"
}

# 3c. Add yourself as PROJECT_OWNER so the project appears in the UI
resource "awscc_datazone_project_membership" "admin_membership" {
  domain_identifier  = aws_datazone_domain.unified_studio.id
  project_identifier = awscc_datazone_project.ml_project.project_id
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