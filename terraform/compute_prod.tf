resource "aws_instance" "prod_app" {
  ami                    = data.aws_ami.amazon_linux.id
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.prod.id
  vpc_security_group_ids = [aws_security_group.prod.id]
  iam_instance_profile   = aws_iam_instance_profile.prod_instance.name

  # This one runs around the clock on purpose, same as dev/uat - the
  # difference is blueeagle-cost-stop-nonprod must NEVER act on it. Use
  # this instance specifically to test that the exclusion actually holds.
  tags = {
    Name        = "blueeagle-prod-app-01"
    Environment = "prod"
  }
}
