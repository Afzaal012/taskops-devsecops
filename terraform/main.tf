terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}
provider "aws" {
  region = var.region
}
data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
}
resource "aws_vpc" "lab" {
  cidr_block = "10.50.0.0/16"
  enable_dns_support = true
  enable_dns_hostnames = true
  tags = { Name = "taskops-vpc" }
}
resource "aws_internet_gateway" "lab" {
  vpc_id = aws_vpc.lab.id
}
resource "aws_subnet" "lab" {
  vpc_id = aws_vpc.lab.id
  cidr_block = "10.50.1.0/24"
  map_public_ip_on_launch = true
}
resource "aws_route_table" "lab" {
  vpc_id = aws_vpc.lab.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.lab.id
  }
}
resource "aws_route_table_association" "lab" {
  subnet_id = aws_subnet.lab.id
  route_table_id = aws_route_table.lab.id
}
resource "aws_security_group" "lab" {
  name = "taskops-ssh"
  vpc_id = aws_vpc.lab.id
  ingress {
    description = "SSH only from your public IP"
    from_port = 22
    to_port = 22
    protocol = "tcp"
    cidr_blocks = [var.admin_cidr]
  }
  egress {
    from_port = 0
    to_port = 0
    protocol = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_key_pair" "lab" {
  key_name_prefix = "taskops-"
  public_key = file(pathexpand(var.public_key_path))
}
resource "aws_instance" "lab" {
  ami = data.aws_ssm_parameter.ubuntu.value
  instance_type = var.instance_type
  subnet_id = aws_subnet.lab.id
  vpc_security_group_ids = [aws_security_group.lab.id]
  key_name = aws_key_pair.lab.key_name
  metadata_options {
    http_tokens = "required"
  }
  root_block_device {
    volume_type = "gp3"
    volume_size = 60
    encrypted = true
  }
  tags = { Name = "taskops-lab" }
}
