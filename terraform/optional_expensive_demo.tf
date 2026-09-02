# Both resources in this file are OFF by default (see variables.tf) because
# they carry a real ongoing hourly cost regardless of whether anything
# uses them - which would be a strange thing for a cost-optimization
# project's own baseline to leave running by default. Turn one on
# temporarily to test the corresponding Lambda, confirm it behaves
# correctly, then turn it back off and re-apply.

# --- Idle NAT Gateway, for blueeagle-cost-cleanup-vpc-resources -------------

resource "aws_eip" "dev_nat_demo" {
  count  = var.create_demo_nat_gateway ? 1 : 0
  domain = "vpc"

  tags = {
    Name        = "blueeagle-dev-nat-demo-eip"
    Environment = "dev"
  }
}

resource "aws_nat_gateway" "dev_demo" {
  count         = var.create_demo_nat_gateway ? 1 : 0
  allocation_id = aws_eip.dev_nat_demo[0].id
  subnet_id     = aws_subnet.dev.id

  tags = {
    Name        = "blueeagle-dev-nat-demo"
    Environment = "dev"
  }
}

# --- Orphaned Transit Gateway attachment, for blueeagle-cost-cleanup-transit-gateway ---

resource "aws_ec2_transit_gateway" "demo" {
  count       = var.create_demo_transit_gateway ? 1 : 0
  description = "blueeagle-dev-tgw-demo - deliberately unused once created"

  tags = {
    Name        = "blueeagle-dev-tgw-demo"
    Environment = "dev"
  }
}

# INTENTIONAL FINDING when enabled: attached, but nothing routes through
# it - no route table entries reference this attachment anywhere. That's
# what makes it an orphan rather than a working piece of the network.
resource "aws_ec2_transit_gateway_vpc_attachment" "demo" {
  count              = var.create_demo_transit_gateway ? 1 : 0
  transit_gateway_id = aws_ec2_transit_gateway.demo[0].id
  vpc_id             = aws_vpc.dev.id
  subnet_ids         = [aws_subnet.dev.id]

  tags = {
    Name        = "blueeagle-dev-tgw-attachment-demo"
    Environment = "dev"
  }
}
