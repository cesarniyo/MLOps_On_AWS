provider "aws" {
  region  = "us-east-2"
  # profile = "default"
  # access_key = var.AWS_ACCESS_KEY_ID
  # secret_key = var.AWS_SECRET_ACCESS_KEY
}


provider "awscc" {
  region = "us-east-2"
}