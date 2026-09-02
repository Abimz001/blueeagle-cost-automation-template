# INTENTIONAL FINDING (Phase 1 audit target): same story as dev - a
# volume nobody attached to anything.
resource "aws_ebs_volume" "uat_orphan" {
  availability_zone = data.aws_availability_zones.available.names[0]
  size              = 10
  type              = "gp3"

  tags = {
    Name        = "blueeagle-uat-orphan-vol"
    Environment = "uat"
  }
}

# INTENTIONAL FINDING (Phase 1 audit target): an unused Elastic IP in UAT.
resource "aws_eip" "uat_unused" {
  domain = "vpc"

  tags = {
    Name        = "blueeagle-uat-unused-eip"
    Environment = "uat"
  }
}
