resource "aws_instance" "dev_app" {
  ami                    = data.aws_ami.amazon_linux.id
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.dev.id
  vpc_security_group_ids = [aws_security_group.dev.id]
  iam_instance_profile   = aws_iam_instance_profile.dev_instance.name

  # INTENTIONAL FINDING (Phase 1 audit target): gp2 root volume. This is
  # the gp2-to-gp3 migration candidate Phase 1 asks the engineer to find
  # and Phase 3 asks them to convert - don't change this to gp3 here.
  root_block_device {
    volume_size = 8
    volume_type = "gp2"
  }

  # INTENTIONAL FINDING (Phase 1/Phase 4 target): this instance runs
  # around the clock despite being dev. It's exactly what
  # blueeagle-cost-stop-nonprod is meant to stop outside working hours.
  tags = {
    Name        = "blueeagle-dev-app-01"
    Environment = "dev"
  }
}

# This instance exists purely so an AMI can be baked from it below. Once
# the AMI exists, whether this source instance is still running is
# irrelevant to the "unused AMI" finding - the AMI is unused because
# nothing is launched FROM it, not because of what it was baked from.
resource "aws_instance" "dev_legacy" {
  ami                    = data.aws_ami.amazon_linux.id
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.dev.id
  vpc_security_group_ids = [aws_security_group.dev.id]
  iam_instance_profile   = aws_iam_instance_profile.dev_instance.name

  tags = {
    Name        = "blueeagle-dev-legacy-01"
    Environment = "dev"
  }
}

# INTENTIONAL FINDING (Phase 1 audit target): an AMI with no instance
# currently launched from it. blueeagle-cost-cleanup-amis exists to find
# and deregister exactly this, along with its backing snapshot.
resource "aws_ami_from_instance" "dev_legacy" {
  name                    = "blueeagle-dev-legacy-ami"
  source_instance_id      = aws_instance.dev_legacy.id
  snapshot_without_reboot = true

  tags = {
    Name        = "blueeagle-dev-legacy-ami"
    Environment = "dev"
  }
}
