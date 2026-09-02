# INTENTIONAL FINDING (Phase 1 audit target): a volume nobody attached to
# anything. This is exactly what blueeagle-cost-cleanup-unattached-volumes
# snapshots and deletes.
resource "aws_ebs_volume" "dev_orphan" {
  availability_zone = data.aws_availability_zones.available.names[0]
  size              = 10
  type              = "gp3"

  tags = {
    Name        = "blueeagle-dev-orphan-vol"
    Environment = "dev"
  }
}

# INTENTIONAL FINDING (Phase 1 audit target): an old snapshot with no
# obvious retention reason - the exact kind of thing
# blueeagle-cost-cleanup-snapshots ages out.
resource "aws_ebs_snapshot" "dev_old" {
  volume_id = aws_ebs_volume.dev_orphan.id

  tags = {
    Name        = "blueeagle-dev-old-snapshot"
    Environment = "dev"
  }
}

# INTENTIONAL FINDING (Phase 1 audit target): an Elastic IP with nothing
# attached - AWS bills for this whether it's used or not.
resource "aws_eip" "dev_unused" {
  domain = "vpc"

  tags = {
    Name        = "blueeagle-dev-unused-eip"
    Environment = "dev"
  }
}

# INTENTIONAL FINDING (Phase 1 audit target): an unattached ENI - the
# "other VPC-consuming resources" blueeagle-cost-cleanup-vpc-resources
# is meant to find and clean up.
resource "aws_network_interface" "dev_orphan" {
  subnet_id = aws_subnet.dev.id

  tags = {
    Name        = "blueeagle-dev-orphan-eni"
    Environment = "dev"
  }
}
