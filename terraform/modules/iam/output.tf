output "smus_domain_role_arn" {
  value = aws_iam_role.smus_domain.arn
}

output "sagemaker_exec_role_arn" {
  value = aws_iam_role.sagemaker_exec.arn
}
