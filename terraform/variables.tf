variable "aws_region" {
  description = "Region to provision the baseline environment in"
  type        = string
  default     = "eu-west-2"
}

variable "project_tag" {
  description = "Project tag value applied to every resource"
  type        = string
  default     = "blueeagle-core-app"
}

variable "owner_tag" {
  description = "Owner tag value - set this to your own name/team before applying"
  type        = string
  default     = "change-me"
}

variable "instance_type" {
  description = "Instance type for every placeholder EC2 instance in this baseline"
  type        = string
  default     = "t3.micro"
}

variable "create_demo_nat_gateway" {
  description = <<-EOT
    Whether to create a genuinely idle NAT Gateway in dev, purely so
    blueeagle-cost-cleanup-vpc-resources has a real one to alert on.
    Defaults to false because a NAT Gateway has a real hourly cost and
    this whole project is about NOT paying for things nobody uses -
    provisioning one by default would undercut the point. Flip this on
    temporarily to test that one code path, then flip it back off and
    apply again.
  EOT
  type    = bool
  default = false
}

variable "create_demo_transit_gateway" {
  description = <<-EOT
    Whether to create a Transit Gateway with an orphaned VPC attachment,
    purely so blueeagle-cost-cleanup-transit-gateway has something real
    to inventory. Defaults to false for the same reason as the NAT
    Gateway toggle above - TGW attachments bill hourly regardless of
    whether anything uses them.
  EOT
  type    = bool
  default = false
}
