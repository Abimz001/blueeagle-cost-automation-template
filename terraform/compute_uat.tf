resource "aws_instance" "uat_app" {
  ami                    = data.aws_ami.amazon_linux.id
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.uat.id
  vpc_security_group_ids = [aws_security_group.uat.id]
  iam_instance_profile   = aws_iam_instance_profile.uat_instance.name

  # INTENTIONAL FINDING (Phase 1/Phase 4 target): runs around the clock
  # despite being UAT - blueeagle-cost-stop-nonprod's other target,
  # alongside dev.
  tags = {
    Name        = "blueeagle-uat-app-01"
    Environment = "uat"
  }
}
