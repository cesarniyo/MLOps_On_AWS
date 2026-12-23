output "smus_domain_role_arn" {
  value      = aws_iam_role.smus_domain.arn
  depends_on = [aws_iam_role_policy_attachment.smus_domain_policies]
}

output "sagemaker_exec_role_arn" {
  value = aws_iam_role.sagemaker_exec.arn
  depends_on = [
    aws_iam_role_policy_attachment.sagemaker_exec_policies,
    aws_iam_role_policy_attachment.attach_s3_access
  ]
}

