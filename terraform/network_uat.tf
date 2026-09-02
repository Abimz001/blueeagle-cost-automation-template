resource "aws_vpc" "uat" {
  cidr_block           = "10.20.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = {
    Name        = "blueeagle-uat-vpc"
    Environment = "uat"
  }
}

resource "aws_internet_gateway" "uat" {
  vpc_id = aws_vpc.uat.id

  tags = {
    Name        = "blueeagle-uat-igw"
    Environment = "uat"
  }
}

resource "aws_subnet" "uat" {
  vpc_id                  = aws_vpc.uat.id
  cidr_block              = "10.20.0.0/24"
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = true

  tags = {
    Name        = "blueeagle-uat-subnet"
    Environment = "uat"
  }
}

resource "aws_route_table" "uat" {
  vpc_id = aws_vpc.uat.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.uat.id
  }

  tags = {
    Name        = "blueeagle-uat-rt"
    Environment = "uat"
  }
}

resource "aws_route_table_association" "uat" {
  subnet_id      = aws_subnet.uat.id
  route_table_id = aws_route_table.uat.id
}

resource "aws_security_group" "uat" {
  name        = "blueeagle-uat-app-sg"
  description = "UAT placeholder workload - outbound only, reached via SSM"
  vpc_id      = aws_vpc.uat.id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name        = "blueeagle-uat-app-sg"
    Environment = "uat"
  }
}
