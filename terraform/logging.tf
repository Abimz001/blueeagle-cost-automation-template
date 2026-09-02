# INTENTIONAL FINDING, all three (Phase 1 audit target): none of these
# have retention_in_days set, which means "never expire" - the default,
# and rarely what anyone actually wants. blueeagle-cost-log-retention-
# enforcer exists to find log groups exactly like these and fix them.

resource "aws_cloudwatch_log_group" "dev_app" {
  name = "/blueeagle/dev/app"

  tags = {
    Name        = "blueeagle-dev-app-logs"
    Environment = "dev"
  }
}

resource "aws_cloudwatch_log_group" "uat_app" {
  name = "/blueeagle/uat/app"

  tags = {
    Name        = "blueeagle-uat-app-logs"
    Environment = "uat"
  }
}

resource "aws_cloudwatch_log_group" "prod_app" {
  name = "/blueeagle/prod/app"

  tags = {
    Name        = "blueeagle-prod-app-logs"
    Environment = "prod"
  }
}
