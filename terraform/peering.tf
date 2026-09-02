# INTENTIONAL FINDING (Phase 1 audit target): a peering connection
# someone requested and nobody ever accepted. Deliberately no accepter
# resource here - that's what leaves it sitting in pending-acceptance,
# which is exactly the abandoned-handshake state
# blueeagle-cost-cleanup-vpc-resources treats as safe to auto-delete.
resource "aws_vpc_peering_connection" "dev_to_uat" {
  vpc_id      = aws_vpc.dev.id
  peer_vpc_id = aws_vpc.uat.id
  auto_accept = false

  tags = {
    Name        = "blueeagle-dev-uat-peering"
    Environment = "dev"
  }
}
