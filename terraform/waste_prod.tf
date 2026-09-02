# INTENTIONAL FINDING (Phase 1 audit target): even Prod accumulates this
# kind of waste - e.g. an EIP reserved for a failover path that was never
# actually released after the failover plan changed.
resource "aws_eip" "prod_unused" {
  domain = "vpc"

  tags = {
    Name        = "blueeagle-prod-unused-eip"
    Environment = "prod"
  }
}
