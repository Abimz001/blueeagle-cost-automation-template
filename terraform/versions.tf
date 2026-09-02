terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

# NOTE: Environment is deliberately NOT set here. This account holds
# dev, uat, and prod side by side - Environment has to be set explicitly
# on every individual resource below (dev/uat/prod), not defaulted
# account-wide. Project, ManagedBy, and Owner are safe to default
# everywhere since they don't vary by environment.
provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project   = var.project_tag
      ManagedBy = "terraform"
      Owner     = var.owner_tag
    }
  }
}
