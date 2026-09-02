# One role per environment rather than one shared role, so every IAM
# resource in this account - not just EC2/storage/network - carries a
# clean, single Environment tag rather than an ambiguous shared one.

resource "aws_iam_role" "dev_instance" {
  name = "blueeagle-dev-instance-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = {
    Name        = "blueeagle-dev-instance-role"
    Environment = "dev"
  }
}

resource "aws_iam_role_policy_attachment" "dev_ssm" {
  role       = aws_iam_role.dev_instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "dev_instance" {
  name = "blueeagle-dev-instance-profile"
  role = aws_iam_role.dev_instance.name
}

resource "aws_iam_role" "uat_instance" {
  name = "blueeagle-uat-instance-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = {
    Name        = "blueeagle-uat-instance-role"
    Environment = "uat"
  }
}

resource "aws_iam_role_policy_attachment" "uat_ssm" {
  role       = aws_iam_role.uat_instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "uat_instance" {
  name = "blueeagle-uat-instance-profile"
  role = aws_iam_role.uat_instance.name
}

resource "aws_iam_role" "prod_instance" {
  name = "blueeagle-prod-instance-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = {
    Name        = "blueeagle-prod-instance-role"
    Environment = "prod"
  }
}

resource "aws_iam_role_policy_attachment" "prod_ssm" {
  role       = aws_iam_role.prod_instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "prod_instance" {
  name = "blueeagle-prod-instance-profile"
  role = aws_iam_role.prod_instance.name
}
