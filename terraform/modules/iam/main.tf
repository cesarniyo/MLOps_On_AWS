data "aws_caller_identity" "current" {}

locals {
  datazone_service       = join(".", ["datazone", "amazonaws", "com"])
  sagemaker_service      = join(".", ["sagemaker", "amazonaws", "com"])
  cloudformation_service = join(".", ["cloudformation", "amazonaws", "com"])
}

# ==========================================
# 1. UNIFIED STUDIO DOMAIN & PROVISIONING ROLE
# ==========================================
resource "aws_iam_role" "smus_domain" {
  name = "${var.name_prefix}-smus-domain-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = local.datazone_service
        }
        Action = [
          "sts:AssumeRole",
          "sts:TagSession",
          "sts:SetContext"
        ]
        Condition = {
          StringEquals = {
            "aws:SourceAccount" = data.aws_caller_identity.current.account_id
          }
          "ForAllValues:StringLike" = {
            "aws:TagKeys" = ["datazone*"]
          }
        }
      },
      {
        Effect = "Allow"
        Principal = {
          Service = [
            local.datazone_service,
            local.cloudformation_service
          ]
        }
        Action = "sts:AssumeRole"
        Condition = {
          StringEquals = {
            "aws:SourceAccount" = data.aws_caller_identity.current.account_id
          }
        }
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "smus_domain_policies" {
  for_each = toset([
    "arn:aws:iam::aws:policy/service-role/SageMakerStudioDomainExecutionRolePolicy",
    "arn:aws:iam::aws:policy/service-role/SageMakerStudioDomainServiceRolePolicy",
    "arn:aws:iam::aws:policy/AWSCloudFormationFullAccess",
    "arn:aws:iam::aws:policy/AmazonDataZoneFullAccess",
    "arn:aws:iam::aws:policy/AWSGlueConsoleFullAccess",
    "arn:aws:iam::aws:policy/AmazonS3FullAccess",
    "arn:aws:iam::aws:policy/IAMFullAccess",
    "arn:aws:iam::aws:policy/AmazonSageMakerFullAccess"
  ])

  role       = aws_iam_role.smus_domain.name
  policy_arn = each.value
}

resource "aws_iam_role_policy" "smus_domain_lakeformation" {
  name = "${var.name_prefix}-smus-domain-lakeformation"
  role = aws_iam_role.smus_domain.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["lakeformation:*"]
        Resource = "*"
      }
    ]
  })
}



# ==========================================
# 2. SAGEMAKER COMPUTE & PROJECT EXECUTION ROLE
# ==========================================
resource "aws_iam_role" "sagemaker_exec" {
  name = "${var.name_prefix}-sagemaker-exec-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = [
            local.sagemaker_service,
            local.datazone_service
          ]
        }
        Action = [
          "sts:AssumeRole",
          "sts:TagSession"
        ]
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "sagemaker_exec_policies" {
  for_each = toset([
    "arn:aws:iam::aws:policy/AmazonSageMakerFullAccess",
    "arn:aws:iam::aws:policy/AmazonDataZoneFullUserAccess"
  ])

  role       = aws_iam_role.sagemaker_exec.name
  policy_arn = each.value
}

# ==========================================
# 3. CUSTOM S3 ACCESS FOR SAGEMAKER
# ==========================================
resource "aws_iam_policy" "s3_access" {
  name        = "${var.name_prefix}-sagemaker-s3-access"
  description = "Allow SageMaker jobs, notebooks, and endpoints to access S3 bucket cesar5000"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = ["s3:*"]
        Resource = [
          "arn:aws:s3:::cesar5000",
          "arn:aws:s3:::cesar5000/*"
        ]
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "attach_s3_access" {
  role       = aws_iam_role.sagemaker_exec.name
  policy_arn = aws_iam_policy.s3_access.arn
}
