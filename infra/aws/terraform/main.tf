# BharatLaw AI — AWS Mumbai (ap-south-1) Single-Origin Online Mode + Website
# Uses default VPC + one EC2 instance running infra/docker/Dockerfile.online + external Neon Postgres.
# NOTE: Public IPv4 addresses consume AWS Free Plan credits gradually; stop/destroy when idle.

data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

# Latest official Ubuntu Server 24.04 LTS AMI (Canonical owner 099720109477)
data "aws_ami" "ubuntu_2404" {
  most_recent = true
  owners      = ["099720109477"]

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "random_password" "app_secret_key" {
  length  = 64
  special = false
}

resource "aws_security_group" "bharatlaw" {
  name_prefix = "${var.project_name}-sg-"
  description = "Allow HTTP/HTTPS (and optional restricted SSH) for BharatLaw AI."
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "HTTP"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "HTTPS"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  dynamic "ingress" {
    for_each = var.ssh_allowed_cidr != "" ? [var.ssh_allowed_cidr] : []
    content {
      description = "Restricted SSH"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = [ingress.value]
    }
  }

  egress {
    description = "Allow outbound HTTPS/DNS/DB traffic"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name    = "${var.project_name}-sg"
    Project = var.project_name
  }
}

resource "aws_instance" "bharatlaw" {
  ami                         = data.aws_ami.ubuntu_2404.id
  instance_type               = var.instance_type
  subnet_id                   = data.aws_subnets.default.ids[0]
  vpc_security_group_ids      = [aws_security_group.bharatlaw.id]
  associate_public_ip_address = true
  key_name                    = var.key_pair_name != "" ? var.key_pair_name : null

  metadata_options {
    http_tokens   = "required" # Enforce IMDSv2
    http_endpoint = "enabled"
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_gb
    encrypted             = true
    delete_on_termination = true
  }

  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    repo_url      = var.repo_url
    repo_branch   = var.repo_branch
    database_url  = var.database_url
    secret_key    = random_password.app_secret_key.result
    public_domain = var.public_domain
    llm_base_url  = var.llm_base_url
    llm_model     = var.llm_model
    model_v1_url  = var.model_v1_url
    model_v2_url  = var.model_v2_url
    model_v3_url  = var.model_v3_url
  })

  user_data_replace_on_change = false

  tags = {
    Name    = var.project_name
    Project = var.project_name
    Mode    = "online-single-origin"
  }
}

resource "aws_eip" "bharatlaw" {
  instance = aws_instance.bharatlaw.id
  domain   = "vpc"

  tags = {
    Name    = "${var.project_name}-eip"
    Project = var.project_name
  }
}
